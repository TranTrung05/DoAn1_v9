// Hình minh hoạ phẳng cho 8 sản phẩm mẫu (thay bằng ảnh thật khi có catalog).
const S = { stroke: "#0f172a", strokeWidth: 2.5, strokeLinejoin: "round", strokeLinecap: "round" };

const art = {
  sneaker: (
    <>
      <path d="M22 92c0-14 6-30 14-38l12 10c10 8 24 10 34 4l8-6c10 10 26 16 40 18 10 2 16 8 16 16v6H22z" fill="#fff" {...S} />
      <path d="M22 98h124v8a6 6 0 0 1-6 6H28a6 6 0 0 1-6-6z" fill="#0f766e" {...S} />
      <path d="M58 70l6 8M70 68l6 8M82 64l6 8" {...S} fill="none" />
      <path d="M104 86c12 2 24 4 34 4" stroke="#fbbf24" strokeWidth="5" strokeLinecap="round" fill="none" />
    </>
  ),
  runner: (
    <>
      <path d="M22 92c0-14 6-30 14-38l12 10c10 8 24 10 34 4l8-6c10 10 26 16 40 18 10 2 16 8 16 16v6H22z" fill="#1e293b" {...S} />
      <path d="M22 98h124v8a6 6 0 0 1-6 6H28a6 6 0 0 1-6-6z" fill="#f8fafc" {...S} />
      <path d="M58 70l6 8M70 68l6 8M82 64l6 8" stroke="#f8fafc" strokeWidth="2.5" strokeLinecap="round" fill="none" />
      <path d="M100 84c14 2 28 6 38 6" stroke="#2dd4bf" strokeWidth="5" strokeLinecap="round" fill="none" />
    </>
  ),
  tshirt: (
    <>
      <path d="M58 30l-30 16 12 22 12-6v58h56V62l12 6 12-22-30-16c-4 10-12 16-22 16S62 40 58 30z" fill="#fff" {...S} />
      <path d="M62 84h44" stroke="#0f766e" strokeWidth="6" strokeLinecap="round" />
    </>
  ),
  jacket: (
    <>
      <path d="M58 32L32 44l-10 66h16l12-46z" fill="#2f5d8f" {...S} />
      <path d="M110 32l26 12 10 66h-16l-12-46z" fill="#2f5d8f" {...S} />
      <path d="M58 32h52l8 32v56H50V64z" fill="#3b6ea5" {...S} />
      <path d="M66 32l18 22 18-22" fill="#2f5d8f" {...S} />
      <path d="M84 54v66" {...S} fill="none" />
      <path d="M60 80h14M94 80h14" stroke="#fbbf24" strokeWidth="4" strokeLinecap="round" />
      <circle cx="90" cy="70" r="2" fill="#fef3c7" />
      <circle cx="90" cy="90" r="2" fill="#fef3c7" />
    </>
  ),
  cap: (
    <>
      <path d="M36 86c0-28 20-46 46-46s44 18 44 46z" fill="#0f766e" {...S} />
      <path d="M36 86h90c12 0 22 4 26 10H40c-4 0-6-4-4-10z" fill="#115e59" {...S} />
      <path d="M82 40v46" stroke="#99f6e4" strokeWidth="3" />
      <circle cx="82" cy="40" r="4" fill="#fbbf24" {...S} />
    </>
  ),
  handbag: (
    <>
      <path d="M60 58c0-18 10-28 24-28s24 10 24 28" fill="none" {...S} strokeWidth="4" />
      <path d="M38 58h92l-8 60H46z" fill="#b45309" {...S} />
      <path d="M38 58h92v16H38z" fill="#92400e" {...S} />
      <rect x="76" y="68" width="16" height="12" rx="2" fill="#fcd34d" {...S} />
    </>
  ),
  sunglasses: (
    <>
      <path d="M26 62h116" {...S} fill="none" />
      <path d="M30 62h44c0 18-8 30-22 30S30 80 30 62z" fill="#0f172a" {...S} />
      <path d="M94 62h44c0 18-8 30-22 30S94 80 94 62z" fill="#0f172a" {...S} />
      <path d="M40 70l10-4M104 70l10-4" stroke="#99f6e4" strokeWidth="3" strokeLinecap="round" />
      <path d="M74 64c4-4 16-4 20 0" fill="none" {...S} />
    </>
  ),
  backpack: (
    <>
      <path d="M66 36c0-10 8-14 18-14s18 4 18 14" fill="none" {...S} />
      <path d="M48 52c0-10 8-18 18-18h36c10 0 18 8 18 18v60a8 8 0 0 1-8 8H56a8 8 0 0 1-8-8z" fill="#0f766e" {...S} />
      <path d="M60 80h48v28H60z" fill="#115e59" {...S} />
      <path d="M60 92h48" stroke="#fbbf24" strokeWidth="3" />
    </>
  ),
  belt: (
    <>
      <path d="M18 64h132v20H18z" fill="#78350f" {...S} />
      <rect x="66" y="56" width="34" height="36" rx="4" fill="#fcd34d" {...S} />
      <path d="M78 74h28" {...S} />
      <circle cx="124" cy="74" r="2.5" fill="#fef3c7" />
      <circle cx="138" cy="74" r="2.5" fill="#fef3c7" />
    </>
  ),
};

export default function ProductArt({ kind, tint = "#ccfbf1", className = "" }) {
  return (
    <div className={`relative flex items-center justify-center ${className}`} style={{ background: tint }}>
      <svg viewBox="0 0 168 140" className="w-3/4 max-w-[220px]" aria-hidden="true">
        <ellipse cx="84" cy="124" rx="56" ry="6" fill="#0f172a" opacity="0.08" />
        {art[kind]}
      </svg>
    </div>
  );
}
