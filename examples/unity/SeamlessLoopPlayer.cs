// Unity C# seamless BGM loop player for Purple Maple Anime Game BGM (https://bgm.ai-purplemaple.com)
// Supports both zero-code loop-only OGG (*-loop.ogg) and sample-accurate Intro + Loop playback.

using UnityEngine;

public class SeamlessLoopPlayer : MonoBehaviour
{
    [Header("Option 1: Drag *-loop.ogg here for zero-code looping")]
    public AudioClip loopOnlyClip;

    [Header("Option 2: Optional separate Intro + Loop clips (PlayScheduled)")]
    public AudioClip introClip;
    public AudioSource introSource;
    public AudioSource loopSource;

    void Start()
    {
        if (introClip != null && introSource != null && loopSource != null && loopOnlyClip != null)
        {
            double startTime = AudioSettings.dspTime + 0.1;
            double introDuration = (double)introClip.samples / introClip.frequency;

            introSource.clip = introClip;
            introSource.loop = false;
            introSource.PlayScheduled(startTime);

            loopSource.clip = loopOnlyClip;
            loopSource.loop = true;
            loopSource.PlayScheduled(startTime + introDuration);
        }
        else if (loopSource != null && loopOnlyClip != null)
        {
            loopSource.clip = loopOnlyClip;
            loopSource.loop = true;
            loopSource.Play();
        }
    }
}
