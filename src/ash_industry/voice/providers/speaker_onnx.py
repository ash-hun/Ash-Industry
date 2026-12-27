"""[voice] 녹음에서 말소리만 골라 WeSpeaker ONNX 모델로 목소리 특징 숫자를 뽑는다."""

import io
from typing import Any
from pathlib import Path

SAMPLE_RATE = 16000
# 이보다 짧은 말소리로는 사람을 가리지 못한다
MIN_SPEECH_SEC = 0.8
MEL_BINS = 80
# 가장 큰 소리보다 이만큼 작은 구간은 뺀다. 잡음 제거를 거친 완전한 무음이 섞이면 본인 말의 14%를 남으로 봤다
QUIET_BELOW_DB = 30.0


class OnnxSpeakerEmbedder:
    """모델은 처음 쓸 때 올린다. 특징은 모델을 학습할 때와 같은 Kaldi fbank(80, hamming, 평균 빼기)다."""

    def __init__(self, model_path: str) -> None:
        self._model_path = str(Path(model_path).expanduser())
        self._session: Any = None

    def embed(self, audio: bytes) -> list[float] | None:
        """말소리가 MIN_SPEECH_SEC 보다 짧으면 None. 소리는 브라우저 녹음(webm)이나 wav."""
        from faster_whisper.audio import decode_audio
        from faster_whisper.vad import collect_chunks, get_speech_timestamps

        sound = decode_audio(io.BytesIO(audio), sampling_rate=SAMPLE_RATE)
        spans = get_speech_timestamps(sound)
        if sum(span["end"] - span["start"] for span in spans) < MIN_SPEECH_SEC * SAMPLE_RATE:
            return None
        chunks, _ = collect_chunks(sound, spans)
        import numpy as np

        features = self._fbank(np.concatenate(chunks))
        session = self._loaded()
        vector = session.run(None, {session.get_inputs()[0].name: features[None]})[0].reshape(-1)
        return [float(x) for x in vector]

    def _loaded(self) -> Any:
        if self._session is None:
            import onnxruntime

            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = 2
            self._session = onnxruntime.InferenceSession(self._model_path, options)
        return self._session

    @staticmethod
    def _fbank(sound: Any) -> Any:
        import numpy as np
        import kaldi_native_fbank as knf

        options = knf.FbankOptions()
        options.frame_opts.samp_freq = SAMPLE_RATE
        options.frame_opts.dither = 0
        options.frame_opts.window_type = "hamming"
        options.mel_opts.num_bins = MEL_BINS
        fbank = knf.OnlineFbank(options)
        fbank.accept_waveform(SAMPLE_RATE, (sound * 32768).tolist())
        fbank.input_finished()
        frames = np.stack([fbank.get_frame(i) for i in range(fbank.num_frames_ready)])
        power = np.log10(np.exp(frames).sum(1)) * 10
        frames = frames[power > np.percentile(power, 95) - QUIET_BELOW_DB]
        return (frames - frames.mean(0)).astype("float32")
