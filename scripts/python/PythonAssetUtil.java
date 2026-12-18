package funkin.util;

import android.content.Context;
import android.system.Os;
import android.util.Log;

import org.haxe.extension.Extension;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Extracts the bundled CPython standard library from the APK assets and
 * prepares the filesystem environment expected by the native CPython runtime.
 */
public class PythonAssetUtil
{
  private static final String TAG = "FNFCPython";
  private static final String PYTHON_VERSION = "3.13";
  private static final String STDLIB_ASSET = "python3.13.zip";
  private static final String HOME_DIR_NAME = "python";

  /**
   * Extract assets/python3.13.zip into <filesDir>/python and configure TMPDIR.
   *
   * @return Absolute path to the Python home directory, or null on failure.
   */
  public static String preparePythonHome()
  {
    try
    {
      Context context = Extension.mainContext;
      if (context == null)
      {
        Log.e(TAG, "Android context is not available.");
        return null;
      }

      // Python needs TMPDIR for tempfile; Android only sets it on API 33+.
      File cacheDir = context.getCacheDir();
      if (cacheDir != null)
      {
        try
        {
          cacheDir.mkdirs();
          Os.setenv("TMPDIR", cacheDir.getAbsolutePath(), false);
        }
        catch (Throwable t)
        {
          Log.w(TAG, "Failed to set TMPDIR.", t);
        }
      }

      File filesDir = context.getFilesDir();
      if (filesDir == null)
      {
        Log.e(TAG, "Application files directory is not available.");
        return null;
      }

      File pythonHome = new File(filesDir, HOME_DIR_NAME);
      deleteRecursively(pythonHome);

      if (!pythonHome.mkdirs() && !pythonHome.isDirectory())
      {
        Log.e(TAG, "Failed to create " + pythonHome);
        return null;
      }

      extractZip(context, STDLIB_ASSET, pythonHome);

      File sentinel = new File(pythonHome, "lib/python" + PYTHON_VERSION + "/encodings/__init__.py");
      if (!sentinel.isFile())
      {
        Log.e(TAG, "Python standard library extraction is incomplete: missing " + sentinel);
        return null;
      }

      File cwd = new File(pythonHome, "cwd");
      if (!cwd.exists() && !cwd.mkdirs())
      {
        Log.e(TAG, "Failed to create " + cwd);
        return null;
      }

      return pythonHome.getAbsolutePath();
    }
    catch (Throwable t)
    {
      Log.e(TAG, "Failed to prepare Python runtime files.", t);
      return null;
    }
  }

  private static void extractZip(Context context, String assetName, File targetDir) throws IOException
  {
    String targetRoot = targetDir.getCanonicalPath();
    String targetPrefix = targetRoot + File.separator;

    try (InputStream assetStream = context.getAssets().open(assetName);
         ZipInputStream zip = new ZipInputStream(new BufferedInputStream(assetStream)))
    {
      ZipEntry entry;
      byte[] buffer = new byte[16384];
      while ((entry = zip.getNextEntry()) != null)
      {
        String name = entry.getName();
        if (name == null) continue;

        name = name.replace('\\', '/');
        while (name.startsWith("/")) name = name.substring(1);
        if (name.isEmpty()) continue;

        File target = new File(targetDir, name);
        String canonicalPath = target.getCanonicalPath();
        if (!canonicalPath.equals(targetRoot) && !canonicalPath.startsWith(targetPrefix))
        {
          throw new IOException("Unsafe zip entry: " + entry.getName());
        }

        if (entry.isDirectory())
        {
          if (!target.isDirectory() && !target.mkdirs())
          {
            throw new IOException("Failed to create directory " + target);
          }
          continue;
        }

        File parent = target.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs())
        {
          throw new IOException("Failed to create directory " + parent);
        }

        try (OutputStream output = new FileOutputStream(target))
        {
          int read;
          while ((read = zip.read(buffer)) != -1)
          {
            if (read > 0) output.write(buffer, 0, read);
          }
        }
      }
    }
  }

  private static void deleteRecursively(File file)
  {
    if (file == null || !file.exists()) return;

    File[] children = file.listFiles();
    if (children != null)
    {
      for (File child : children)
      {
        deleteRecursively(child);
      }
    }

    if (!file.delete() && file.exists())
    {
      Log.w(TAG, "Failed to delete " + file);
    }
  }
}
