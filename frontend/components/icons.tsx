/**
 * The app's icons, drawn by hand on a 24 by 24 grid: one line width, round ends, one filled
 * accent. The part with a class of its own moves while its link or button (.lively) is hovered or
 * has the keyboard focus; see motion.css.
 */
const ICONS = {
  home: (
    <>
      <path className="i-puff" d="M17.300 4.200c-1-.9.900-1.500 0-2.700" />
      <path d="M3 11.600 11.300 4q.7-.6 1.400 0L21 11.600M15.800 6.700V5.600h2.700v3.500" />
      <path d="M5.200 10v8.600q0 1.500 1.500 1.500h10.600q1.500 0 1.500-1.500V10" />
      <path className="i-door" d="M9.900 20v-4.700q0-1.200 1.200-1.200h1.800q1.200 0 1.200 1.200V20" />
    </>
  ),
  explore: (
    <>
      <circle cx="12" cy="12" r="8.900" />
      <path
        className="i-needle"
        fill="currentColor"
        d="m15.900 8.100-2.300 5.500-5.500 2.300 2.300-5.500Z"
      />
    </>
  ),
  genie: (
    <>
      <path className="i-steam" d="M11.300 8.200C9 6.600 13.300 5 11.300 2.300" />
      <path className="i-steam" d="M15 7.600c-1.600-1.300 1.300-2.500 0-4.400" />
      <path d="M5.900 11.800h10.300c1.900 0 2.900-1.300 5.300-1.500-.8 3.700-3.700 6.800-7.900 7.100H10c-2.500-.2-4-2.500-4.100-5.600Z" />
      <path d="M6 12.500c-3.600-1-4.700 3.300.9 3.300M9.700 20.800h5M12.200 17.500v3.200M9.300 11.700q2.700-3.600 5.300 0" />
    </>
  ),
  deals: (
    <g className="i-tag">
      <path d="M4 12.300V5.600Q4 4 5.600 4h6.700q.8 0 1.400.6l6.200 6.200q1.200 1.200 0 2.400l-6.700 6.700q-1.200 1.200-2.400 0l-6.200-6.200q-.6-.6-.6-1.400Z" />
      <circle cx="8.300" cy="8.300" r="1.300" fill="currentColor" />
      <path d="m11.200 14.700 3.500-3.500" />
    </g>
  ),
  orders: (
    <g className="i-scooter">
      <path d="M2.800 14.800c.3-2.500 2-3.700 4.400-3.700h2.900v2.300q0 1.400 1.400 1.400h2.200c.3-2.600 1.500-4 3.400-4.600L15.700 5h-2.400M17.100 10.200l1.300 2.800" />
      <path d="M3.300 7.300h5.400v3.800H3.300ZM9 17.300h6.300" />
      <g className="i-wheel">
        <circle cx="6.300" cy="17.300" r="2.500" />
        <path d="M6.300 15.900v1.400" />
      </g>
      <g className="i-wheel">
        <circle cx="18" cy="17.300" r="2.500" />
        <path d="M18 15.900v1.400" />
      </g>
    </g>
  ),
  together: (
    <>
      <g className="i-left">
        <circle cx="8" cy="8.300" r="3" />
        <path d="M2.500 19.300c0-3.800 2.200-6 5.500-6 1.700 0 3 .6 4 1.600" />
      </g>
      <g className="i-right">
        <circle cx="16.300" cy="9.300" r="2.600" />
        <path d="M11.300 19.600c0-3.300 2-5.300 5-5.300s5 2 5 5.300" />
      </g>
    </>
  ),
  cart: (
    <g className="i-basket">
      <path d="M3.200 9.600h17.600l-1.600 8.500q-.4 1.900-2.300 1.900H7.100q-1.900 0-2.300-1.900Z" />
      <path d="m7.300 9.400 3-5.400M16.700 9.400l-3-5.400M9.500 13v3.400M14.500 13v3.400" />
    </g>
  ),
  person: (
    <g className="i-nod">
      <circle cx="12" cy="8.200" r="3.900" />
      <path d="M4.500 20.200c.4-4.300 3.300-6.500 7.500-6.500s7.100 2.200 7.500 6.500" />
    </g>
  ),
  theme: (
    <g className="i-turn">
      <circle cx="12" cy="12" r="8.500" />
      <path fill="currentColor" d="M12 3.500a8.500 8.500 0 0 1 0 17Z" />
    </g>
  ),
  apps: (
    <>
      <path className="i-plug" d="M8.700 3v4M15.300 3v4M6 7.200h12v3.500c0 3.400-2.300 5.500-6 5.500s-6-2.100-6-5.500Z" />
      <path d="M12 16.400V21" />
    </>
  ),
  filters: (
    <>
      <path d="M3.500 7.500h9.200M18.300 7.500h2.200M3.500 16.500h2.200M11.300 16.500h9.200" />
      <circle cx="15.500" cy="7.500" r="2.500" />
      <circle cx="8.500" cy="16.500" r="2.500" />
    </>
  ),
  search: (
    <g className="i-nod">
      <circle cx="10.500" cy="10.500" r="6.500" />
      <path d="m15.400 15.400 5.100 5.100" />
    </g>
  ),
  bell: (
    <g className="i-tag">
      <path d="M12 4.300c-3.700 0-5.700 2.500-5.700 5.700 0 4.300-1.500 5.200-2 6.600h15.400c-.5-1.400-2-2.300-2-6.600 0-3.200-2-5.700-5.700-5.700ZM12 4.300V2.800" />
      <path d="M9.700 19.300a2.500 2.500 0 0 0 4.600 0" />
    </g>
  ),
  heart: (
    <path d="M12 20C6.500 16.200 3.300 13 3.300 9.100c0-2.700 2-4.700 4.500-4.700 1.800 0 3.300.9 4.200 2.600.9-1.700 2.400-2.600 4.200-2.600 2.500 0 4.500 2 4.500 4.700C20.700 13 17.500 16.200 12 20Z" />
  ),
  help: (
    <>
      <circle cx="12" cy="12" r="8.900" />
      <path className="i-nod" d="M9.500 9.600c.1-1.500 1.100-2.400 2.600-2.400s2.500.9 2.500 2.200c0 1.900-2.500 2-2.500 4.200M12.100 16.700v.1" />
    </>
  ),
  close: <path d="m6.500 6.500 11 11m0-11-11 11" />,
  lock: (
    <>
      <path d="M6.800 10.500h10.400q1.800 0 1.800 1.800v6q0 1.800-1.800 1.800H6.800Q5 20.100 5 18.300v-6q0-1.800 1.800-1.800Z" />
      <path d="M8 10.300V7.800a4 4 0 0 1 8 0v2.500M12 14.300v2" />
    </>
  ),
  shield: (
    <path d="M12 3.300c2.300 1.600 4.700 2.300 7.300 2.400.3 6.700-1.900 11.900-7.300 15-5.400-3.100-7.600-8.300-7.300-15 2.600-.1 5-.8 7.300-2.400ZM8.500 11.900l2.500 2.500 4.500-4.700" />
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8.500" />
      <path d="M12 7.300V12l3.200 2" />
    </>
  ),
  leave: (
    <>
      <path d="M13.500 4H6.800Q5 4 5 5.800v12.400Q5 20 6.800 20h6.700" />
      <path className="i-arrow" d="M10.300 12H21m-3.700-3.900L21 12l-3.700 3.900" />
    </>
  ),
};
export type IconName = keyof typeof ICONS;

export function Icon({ name, className = "size-6" }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={`shrink-0 overflow-visible ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {ICONS[name]}
    </svg>
  );
}
