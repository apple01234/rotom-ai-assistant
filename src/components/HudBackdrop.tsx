type Props = {
  theme: "pixel" | "grid";
};

export default function HudBackdrop({ theme }: Props) {
  return (
    <div className="pointer-events-none fixed inset-0 overflow-hidden select-none" aria-hidden="true">
      {theme === "pixel" ? (
        <>
          {/* Twilight pixel-world sky inspired by Terraria desktop */}
          <div
            className="absolute inset-0"
            style={{
              background:
                "linear-gradient(180deg, #090e1c 0%, #141a33 34%, #202344 62%, #111526 84%, #070a12 100%)",
            }}
          />
          {/* Ambient radial cyan aura behind Rotom */}
          <div
            className="absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 50% 44%, rgba(56, 242, 255, 0.2) 0%, rgba(255, 94, 31, 0.06) 28%, transparent 62%)",
            }}
          />
          {/* Pixelated landscape silhouette (mountains, giant tree, cozy pixel house, lush grass ridge) */}
          <svg
            viewBox="0 0 1440 900"
            preserveAspectRatio="xMidYMax slice"
            className="absolute inset-0 w-full h-full opacity-75"
            shapeRendering="crispEdges"
          >
            {/* Distant stars */}
            <g fill="#a5f3fc" opacity="0.55">
              <rect x="180" y="96" width="4" height="4" />
              <rect x="340" y="140" width="3" height="3" />
              <rect x="520" y="72" width="4" height="4" />
              <rect x="910" y="88" width="4" height="4" />
              <rect x="1140" y="128" width="3" height="3" />
              <rect x="1290" y="78" width="4" height="4" />
              <rect x="760" y="162" width="3" height="3" />
              <rect x="1030" y="190" width="4" height="4" />
            </g>

            {/* Far purple-slate mountain blocks */}
            <path
              d="M0 640 H140 V580 H220 V520 H340 V560 H420 V620 H540 V660 H920 V610 H1020 V550 H1160 V510 H1280 V560 H1360 V600 H1440 V900 H0 Z"
              fill="#191c34"
            />

            {/* Mid-ground giant pixel tree trunk on left */}
            <g fill="#261d36">
              <rect x="290" y="340" width="120" height="400" />
              <rect x="240" y="380" width="50" height="360" />
              <rect x="410" y="420" width="48" height="320" />
              <rect x="210" y="250" width="260" height="110" fill="#1b2640" />
              <rect x="260" y="190" width="180" height="80" fill="#1d2f4d" />
            </g>

            {/* Right-side pixel crystal spire & small cozy pixel cabin */}
            <g>
              <rect x="1100" y="590" width="128" height="140" fill="#2d2640" />
              <rect x="1084" y="566" width="160" height="28" fill="#443252" />
              <rect x="1116" y="620" width="28" height="28" fill="#fbbf24" opacity="0.85" />
              <rect x="1164" y="620" width="28" height="28" fill="#fbbf24" opacity="0.85" />
              <rect x="1144" y="676" width="32" height="54" fill="#1d182b" />
              {/* Glowing cyan crystal cluster */}
              <rect x="1040" y="688" width="16" height="44" fill="#22d3ee" opacity="0.55" />
              <rect x="1058" y="672" width="12" height="60" fill="#67e8f9" opacity="0.65" />
              {/* Small camp lantern on left */}
              <rect x="520" y="684" width="52" height="48" fill="#3a2838" />
              <rect x="534" y="698" width="18" height="18" fill="#f97316" opacity="0.8" />
            </g>

            {/* Pixel grass & underground soil shelf */}
            <rect x="0" y="728" width="1440" height="16" fill="#2dd4bf" opacity="0.85" />
            <rect x="0" y="744" width="1440" height="14" fill="#10b981" opacity="0.7" />
            {/* Stepped pixel turf teeth */}
            <g fill="#34d399" opacity="0.75">
              {Array.from({ length: 45 }).map((_, i) => (
                <rect
                  key={i}
                  x={i * 32 + ((i * 7) % 12)}
                  y={720 + (i % 2) * 4}
                  width="18"
                  height="10"
                />
              ))}
            </g>
            {/* Dark subterranean soil with subtle ore speckles */}
            <rect x="0" y="758" width="1440" height="142" fill="#0d111e" />
            <g fill="#1e293b">
              <rect x="140" y="790" width="44" height="18" />
              <rect x="460" y="810" width="60" height="20" />
              <rect x="820" y="786" width="52" height="18" />
              <rect x="1180" y="808" width="66" height="20" />
            </g>
          </svg>
        </>
      ) : (
        <>
          {/* Cyber Grid backdrop */}
          <div
            className="absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 50% 45%, #0e1e36 0%, #080f1d 55%, #050810 100%)",
            }}
          />
          <div
            className="absolute inset-0 opacity-25"
            style={{
              backgroundImage:
                "linear-gradient(rgba(56, 242, 255, 0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(56, 242, 255, 0.22) 1px, transparent 1px)",
              backgroundSize: "48px 48px",
            }}
          />
        </>
      )}

      {/* Subtle CRT scanline texture */}
      <div
        className="absolute inset-0 opacity-[0.08]"
        style={{
          backgroundImage:
            "repeating-linear-gradient(0deg, rgba(255,255,255,0.22) 0px, rgba(255,255,255,0.22) 1px, transparent 1px, transparent 4px)",
        }}
      />
    </div>
  );
}
