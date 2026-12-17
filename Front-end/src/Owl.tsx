/**
 * Owlie mascot — SVG copied from the design ("Toggle bar with Owlie mascot").
 * Animation: flies in from the right, lands on the left edge, turns its head,
 * looks around, blinks, then flies off — 14s loop. Wings flap at .16s.
 * Hover makes it hop. Honors prefers-reduced-motion.
 */
export function Owl() {
  return (
    <svg
      className="cute"
      width="56"
      height="56"
      viewBox="0 0 120 120"
      role="img"
      aria-label="Owlie mascot"
      style={{ display: "block", overflow: "visible" }}
    >
      <defs>
        <linearGradient id="owl-gb" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#b07848" />
          <stop offset="1" stopColor="#7a4a28" />
        </linearGradient>
        <clipPath id="owl-ce44">
          <circle cx="44" cy="55" r="13.5" />
        </clipPath>
        <clipPath id="owl-ce76">
          <circle cx="76" cy="55" r="13.5" />
        </clipPath>
      </defs>
      <g className="hov">
        <g className="wf">
          <g className="wl" style={{ transformOrigin: "34px 76px" }}>
            <ellipse cx="12" cy="74" rx="26" ry="11" fill="#7a4a28" transform="rotate(-18 12 74)" />
          </g>
          <g className="wr" style={{ transformOrigin: "86px 76px" }}>
            <ellipse cx="108" cy="74" rx="26" ry="11" fill="#7a4a28" transform="rotate(18 108 74)" />
          </g>
        </g>
        <ellipse cx="50" cy="109" rx="7" ry="4" fill="#f2a93b" />
        <ellipse cx="70" cy="109" rx="7" ry="4" fill="#f2a93b" />
        <ellipse cx="60" cy="80" rx="33" ry="30" fill="url(#owl-gb)" />
        <ellipse cx="60" cy="87" rx="21" ry="20" fill="#f6e6c8" />
        <g fill="none" stroke="#d2b48c" strokeWidth="2" strokeLinecap="round">
          <path d="M51 82q4.5 3 9 0t9 0" />
          <path d="M50 92q5 3 10 0t10 0" />
        </g>
        <g className="wp">
          <ellipse cx="32" cy="84" rx="8" ry="17" fill="#6b3f20" transform="rotate(8 32 84)" />
          <ellipse cx="88" cy="84" rx="8" ry="17" fill="#6b3f20" transform="rotate(-8 88 84)" />
        </g>
        <g className="neck" style={{ transformOrigin: "60px 68px" }}>
          <path d="M30 40L30 17L52 31Z" fill="#7a4a28" stroke="#7a4a28" strokeWidth="7" strokeLinejoin="round" />
          <path d="M90 40L90 17L68 31Z" fill="#7a4a28" stroke="#7a4a28" strokeWidth="7" strokeLinejoin="round" />
          <ellipse cx="60" cy="52" rx="43" ry="37" fill="url(#owl-gb)" />
          <circle cx="44" cy="56" r="20" fill="#f6e6c8" />
          <circle cx="76" cy="56" r="20" fill="#f6e6c8" />
          <circle cx="44" cy="55" r="14.5" fill="#fff" stroke="#d9bd94" strokeWidth="1.5" />
          <g clipPath="url(#owl-ce44)">
            <g className="pup">
              <circle cx="44" cy="56" r="10.5" fill="#1a1109" />
              <circle cx="40.5" cy="51.5" r="3.8" fill="#fff" />
              <circle cx="48" cy="59.5" r="1.8" fill="#fff" />
            </g>
            <rect className="lid" x="29" y="40" width="30" height="31" fill="#e8c9a0" style={{ transformOrigin: "44px 40px" }} />
          </g>
          <circle cx="76" cy="55" r="14.5" fill="#fff" stroke="#d9bd94" strokeWidth="1.5" />
          <g clipPath="url(#owl-ce76)">
            <g className="pup">
              <circle cx="76" cy="56" r="10.5" fill="#1a1109" />
              <circle cx="72.5" cy="51.5" r="3.8" fill="#fff" />
              <circle cx="80" cy="59.5" r="1.8" fill="#fff" />
            </g>
            <rect className="lid" x="61" y="40" width="30" height="31" fill="#e8c9a0" style={{ transformOrigin: "76px 40px" }} />
          </g>
          <ellipse cx="29" cy="68" rx="6.5" ry="4" fill="#f08a8a" opacity="0.6" />
          <ellipse cx="91" cy="68" rx="6.5" ry="4" fill="#f08a8a" opacity="0.6" />
          <path d="M55.5 63Q60 59.5 64.5 63Q62.5 71 60 72Q57.5 71 55.5 63Z" fill="#f2a93b" stroke="#d98a1c" strokeWidth="1" strokeLinejoin="round" />
        </g>
      </g>
    </svg>
  );
}
