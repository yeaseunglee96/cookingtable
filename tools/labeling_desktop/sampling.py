"""Uniform sampling positions, including every native frame at maximum FPS."""
import math


def rates(source_fps):
    source_fps = float(source_fps)
    if not math.isfinite(source_fps) or source_fps <= 0:
        raise ValueError('원본 FPS가 올바르지 않습니다.')
    result = [float(i) for i in range(1, math.floor(source_fps) + 1)]
    if not result or not math.isclose(result[-1], source_fps, abs_tol=1e-8):
        result.append(source_fps)
    return result


def validate_rate(rate, source_fps):
    rate = float(rate)
    if not math.isfinite(rate) or not min(1, source_fps) <= rate <= source_fps + 1e-8:
        raise ValueError('분석 FPS는 1fps부터 원본 FPS 사이여야 합니다.')
    return rate


def count(duration, rate, source_fps=None, frame_count=None):
    if source_fps and math.isclose(rate, source_fps, rel_tol=0, abs_tol=1e-8):
        return int(frame_count or round(duration * source_fps))
    return math.ceil(duration * rate - 1e-9)


def time_at(index, rate):
    return index / rate


def context(data):
    """Legacy integer-second caches are API/1fps caches."""
    return (data.get('backend', 'gemini-api'), data.get('model'), data.get('thinking_level'),
            data.get('prompt_version'), float(data.get('sampling_fps', 1)))


class FrameReader:
    def __init__(self, file, source_fps, rate):
        import cv2
        self.cv2 = cv2
        self.cap = cv2.VideoCapture(str(file))
        self.native = math.isclose(rate, source_fps, rel_tol=0, abs_tol=1e-8)
        self.next_index = 0
        if not self.cap.isOpened():
            self.cap.release()
            raise ValueError('원본 영상 프레임을 읽을 수 없습니다.')

    def read(self, index, time_s):
        cv2 = self.cv2
        if self.native:
            if index != self.next_index: self.cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        else:
            self.cap.set(cv2.CAP_PROP_POS_MSEC, time_s * 1000)
        ok, frame = self.cap.read()
        self.next_index = index + 1
        if not ok: raise ValueError(f'{time_s:.6f}초 프레임을 읽을 수 없습니다.')
        if frame.shape[1] > 1280:
            frame = cv2.resize(frame, (1280, round(frame.shape[0] * 1280 / frame.shape[1])))
        ok, encoded = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok: raise ValueError('프레임 JPEG 변환에 실패했습니다.')
        return encoded.tobytes(), dict(frame_width=frame.shape[1], frame_height=frame.shape[0],
            source_frame_index=max(0, round(self.cap.get(cv2.CAP_PROP_POS_FRAMES)) - 1),
            decoded_position_ms=self.cap.get(cv2.CAP_PROP_POS_MSEC))

    def close(self): self.cap.release()
