package funkin.util.plugins;

import flixel.FlxBasic;
#if lime_openal
import lime.media.openal.AL;
#end

/**
 * Engine-level 8D audio.
 *
 * OpenAL places every sound source in front of a virtual listener. Rotating
 * the listener around the Y axis in real time makes the entire game mix
 * orbit around the player's head: music, menu loops, voice lines, UI sounds
 * and sounds added by mods all go through the same audio engine.
 *
 * The build script substitutes the requested speed below.
 */
class EightDPlugin extends FlxBasic
{
  static inline var ROTATION_HZ:Float = __ROTATION_HZ__;
  static inline var TWO_PI:Float = 6.283185307179586;

  static var orientation:Array<Float> = [0.0, 0.0, -1.0, 0.0, 1.0, 0.0];

  var phase:Float = 0.0;

  public function new()
  {
    super();
  }

  public static function initialize():Void
  {
    FlxG.plugins.addPlugin(new EightDPlugin());
  }

  override public function update(elapsed:Float):Void
  {
    super.update(elapsed);

    #if lime_openal
    phase += elapsed * ROTATION_HZ * TWO_PI;
    if (phase >= TWO_PI)
    {
      phase -= TWO_PI;
    }
    else if (phase < 0)
    {
      phase += TWO_PI;
    }

    // Forward vector: (0, 0, -1) at phase 0, rotating around +Y.
    orientation[0] = -Math.sin(phase);
    orientation[2] = -Math.cos(phase);
    AL.listenerfv(AL.ORIENTATION, orientation);
    #end
  }

  override public function destroy():Void
  {
    if (FlxG.plugins.list.contains(this))
    {
      FlxG.plugins.remove(this);
    }

    super.destroy();
  }
}
