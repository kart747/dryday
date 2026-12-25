/** The problem in one picture: a street cut open, and the water that hides its drain. */
export default function Waterline() {
  return (
    <svg className="waterline" viewBox="0 0 360 168" role="img" aria-label="Flood water rises over a street and hides an open drain. DryDay still marks where it is.">
      <path className="road" d="M0 104H214V150H272V104H360V168H0Z" />
      <path className="kerb" d="M0 104H214M272 104H360" />
      <g className="rider" transform="translate(52 48)">
        <circle cx="12" cy="46" r="9" /><circle cx="60" cy="46" r="9" />
        <path d="M12 46h28l12-24h-9M52 22l8 24M4 32h24l8 14" />
        <path d="M22 31l4-19 16 11" /><circle className="head" cx="27" cy="3" r="6.5" />
      </g>
      <g className="flood">
        <path d="M-60 95q15-8 30 0t30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0 30 0V230H-60Z" />
      </g>
      <g className="mark">
        <path className="gap" d="M214 104V150H272V104" />
        <path className="stem" d="M243 62V100" />
        <circle cx="243" cy="40" r="22" /><path className="bang" d="M243 28v14M243 50v1" />
      </g>
    </svg>
  )
}
