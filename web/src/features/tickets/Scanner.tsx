import jsQR from "jsqr";
import { useEffect, useRef, useState } from "react";

/**
 * Reads ticket QR codes with the camera. Works in browsers and in the apps' web view (jsQR on video
 * frames, since iOS has no BarcodeDetector). Calls onCode once per new code; the same code isn't
 * reported again for a few seconds, so one ticket held up to the camera isn't scanned twice.
 */
export function Scanner(props: { onCode: (code: string) => void; paused?: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState<string>();
  const onCode = useRef(props.onCode);
  onCode.current = props.onCode;
  const paused = useRef(props.paused);
  paused.current = props.paused;

  useEffect(() => {
    let stream: MediaStream | undefined;
    let frame = 0;
    let last = { code: "", at: 0 };
    const tick = () => {
      const v = video.current;
      const c = canvas.current;
      if (v && c && v.readyState >= 2 && !paused.current) {
        const w = Math.min(640, v.videoWidth);
        const h = Math.round((v.videoHeight / v.videoWidth) * w) || 480;
        c.width = w;
        c.height = h;
        const g = c.getContext("2d", { willReadFrequently: true });
        if (g) {
          g.drawImage(v, 0, 0, w, h);
          const found = jsQR(g.getImageData(0, 0, w, h).data, w, h, { inversionAttempts: "dontInvert" });
          const now = Date.now();
          if (found?.data && (found.data !== last.code || now - last.at > 4000)) {
            last = { code: found.data, at: now };
            onCode.current(found.data);
          }
        }
      }
      frame = requestAnimationFrame(tick);
    };
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: "environment" }, audio: false })
      .then((s) => {
        stream = s;
        if (video.current) {
          video.current.srcObject = s;
          void video.current.play();
        }
        frame = requestAnimationFrame(tick);
      })
      .catch(() => setError("The camera isn't available. Allow camera access, or search by name instead."));
    if (!navigator.mediaDevices) setError("This device can't use its camera here. Search by name instead.");
    return () => {
      cancelAnimationFrame(frame);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  if (error) return <p className="form-error">{error}</p>;
  return (
    <div className="tix-scanner">
      <video ref={video} playsInline muted aria-label="Camera view for scanning tickets" />
      <canvas ref={canvas} hidden />
      <span className="tix-scanner-frame" aria-hidden="true" />
    </div>
  );
}
