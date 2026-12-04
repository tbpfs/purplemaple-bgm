# RPG Maker MV / MZ Integration Guide

Every full track (`<track-id>.ogg`) in the **Purple Maple Anime Game BGM** library embeds stream-level VorbisComment tags:

- `LOOPSTART=<PCM sample index @ 48000 Hz>`
- `LOOPLENGTH=<loop body length in PCM samples>`

## Zero-Code Setup
1. Download `<track-id>.ogg` (the full version with natural intro) from [bgm.ai-purplemaple.com](https://bgm.ai-purplemaple.com/).
2. Copy the `.ogg` file directly into your project's `audio/bgm/` folder.
3. Select it in RPG Maker MV/MZ's **Play BGM** event command — the engine automatically plays the intro once and loops seamlessly forever without any plugin!
