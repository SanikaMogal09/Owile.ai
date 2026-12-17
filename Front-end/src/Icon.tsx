// SVG paths from the supplied Owlie desktop design.
const icons = {
  owl: (
    <>
      <path d="M5 5l6 3h10l6-3v14a11 11 0 0 1-22 0z"></path>
      <circle cx="11.5" cy="16" r="3"></circle>
      <circle cx="20.5" cy="16" r="3"></circle>
      <path d="M16 19.5l-1.6 2.6h3.2z" fill="currentColor"></path>
    </>
  ),
  home: (
    <>
      <path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"></path>
    </>
  ),
  calendar: (
    <>
      <rect x="3" y="5" width="18" height="16" rx="3"></rect>
      <path d="M8 3v4M16 3v4M3 10h18"></path>
    </>
  ),
  video: (
    <>
      <rect x="3" y="6" width="13" height="12" rx="3"></rect>
      <path d="M16 10l5-3v10l-5-3z"></path>
    </>
  ),
  spark: (
    <>
      <path d="M12 3l2 6 6 3-6 3-2 6-2-6-6-3 6-3z"></path>
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3"></circle>
      <path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"></path>
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9"></circle>
      <path d="M12 7v5l3 2"></path>
    </>
  ),
  check: (
    <>
      <path d="M5 12l5 5 9-10"></path>
    </>
  ),
  play: (
    <>
      <path d="M7 4l13 8-13 8z"></path>
    </>
  ),
  more: (
    <>
      <circle cx="12" cy="5" r="1.2"></circle>
      <circle cx="12" cy="12" r="1.2"></circle>
      <circle cx="12" cy="19" r="1.2"></circle>
    </>
  ),
  arrow: (
    <>
      <path d="M5 12h14M13 6l6 6-6 6"></path>
    </>
  ),
  upload: (
    <>
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M12 17v-6M9 13l3-3 3 3"></path>
    </>
  ),
  chart: (
    <>
      <path d="M6 20V10M12 20V4M18 20v-7"></path>
    </>
  ),
  bell: (
    <>
      <path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4"></path>
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="7"></circle>
      <path d="M20 20l-4-4"></path>
    </>
  ),
  mic: (
    <>
      <rect x="9" y="3" width="6" height="12" rx="3"></rect>
      <path d="M5 11a7 7 0 0 0 14 0M12 18v3"></path>
    </>
  ),
  lock: (
    <>
      <rect x="5" y="11" width="14" height="10" rx="3"></rect>
      <path d="M8 11V8a4 4 0 0 1 8 0v3"></path>
    </>
  ),
  storage: (
    <>
      <ellipse cx="12" cy="6" rx="8" ry="3"></ellipse>
      <path d="M4 6v12c0 2 4 3 8 3s8-1 8-3V6"></path>
    </>
  ),
  person: (
    <>
      <circle cx="12" cy="8" r="4"></circle>
      <path d="M4 21a8 8 0 0 1 16 0"></path>
    </>
  ),
  download: (
    <>
      <path d="M12 4v11M7 11l5 5 5-5M5 20h14"></path>
    </>
  ),
  refresh: (
    <>
      <path d="M4 12a8 8 0 0 1 14-5M20 4v4h-4M20 12a8 8 0 0 1-14 5M4 20v-4h4"></path>
    </>
  ),
  edit: (
    <>
      <path d="M4 20l4-1 11-11-3-3L5 16z"></path>
    </>
  ),
  plus: (
    <>
      <path d="M12 5v14M5 12h14"></path>
    </>
  ),
  close: (
    <>
      <path d="M6 6l12 12M18 6L6 18"></path>
    </>
  ),
};
export type IconName = keyof typeof icons;
export default function Icon({
  name,
  size = 20,
}: {
  name: IconName;
  size?: number;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox={name === "owl" ? "0 0 32 32" : "0 0 24 24"}
      fill="none"
      stroke="currentColor"
      strokeWidth={name === "owl" ? 2 : 1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {icons[name]}
    </svg>
  );
}
