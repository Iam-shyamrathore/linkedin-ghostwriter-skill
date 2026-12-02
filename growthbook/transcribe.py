"""Speech to text for interview recordings. Needs a key for one provider (both have free credits)."""
import json, os, subprocess, tempfile, urllib.request, uuid


def _to_mp3(path):
    out = tempfile.mkstemp(suffix=".mp3")[1]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000",
                    "-c:a", "libmp3lame", "-b:a", "48k", out], check=True)
    return out


def _multipart(fields, fname, data):
    b = uuid.uuid4().hex
    body = b""
    for k, v in fields.items():
        body += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode()
    body += ("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\nContent-Type: audio/mpeg\r\n\r\n" % (b, fname)).encode() + data + ("\r\n--%s--\r\n" % b).encode()
    return body, "multipart/form-data; boundary=" + b


def transcribe(path):
    audio = open(_to_mp3(path), "rb").read()
    if os.environ.get("CARTESIA_API_KEY"):
        body, ctype = _multipart({"model": "ink-whisper", "language": "en"}, "audio.mp3", audio)
        req = urllib.request.Request("https://api.cartesia.ai/stt", data=body, method="POST", headers={
            "Content-Type": ctype, "Cartesia-Version": "2025-04-16", "X-API-Key": os.environ["CARTESIA_API_KEY"]})
        return json.loads(urllib.request.urlopen(req, timeout=300).read())["text"]
    if os.environ.get("DEEPGRAM_API_KEY"):
        req = urllib.request.Request("https://api.deepgram.com/v1/listen?model=nova-3&smart_format=true", data=audio,
                                     method="POST", headers={"Content-Type": "audio/mpeg",
                                                             "Authorization": "Token " + os.environ["DEEPGRAM_API_KEY"]})
        d = json.loads(urllib.request.urlopen(req, timeout=300).read())
        return d["results"]["channels"][0]["alternatives"][0]["transcript"]
    raise SystemExit("Set CARTESIA_API_KEY or DEEPGRAM_API_KEY (both give free credits). Needs ffmpeg installed.")
