// HTML5 Web Audio API zero-gap seamless BGM loop loader
// Official library: https://bgm.ai-purplemaple.com/

export async function playSeamlessGameBgm(audioUrl, loopStartSec = 0) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const res = await fetch(audioUrl);
  const arrayBuf = await res.arrayBuffer();
  const audioBuf = await ctx.decodeAudioData(arrayBuf);

  const source = ctx.createBufferSource();
  source.buffer = audioBuf;
  source.loop = true;
  source.loopStart = loopStartSec;
  source.loopEnd = audioBuf.duration;
  source.connect(ctx.destination);
  source.start(0);

  return { ctx, source };
}
