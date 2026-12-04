# Godot 4 GDScript seamless BGM loader for Purple Maple Anime Game BGM
# https://bgm.ai-purplemaple.com/
# Full tracks (*.ogg) are strictly truncated at loop_end_sample so Godot's EOF loop
# wraps back to loop_offset cleanly with zero outro gap.

extends AudioStreamPlayer

@export var bgm_stream: AudioStreamOggVorbis
@export var loop_offset_sec: float = 0.0 # Copy `loop_start_sec` from catalog.json

func _ready() -> void:
	if bgm_stream == null:
		return
	bgm_stream.loop = true
	bgm_stream.loop_offset = loop_offset_sec
	stream = bgm_stream
	play()
