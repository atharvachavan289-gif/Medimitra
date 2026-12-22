/** MediMitra mark: two overlapping circles ("mitra" means friend) with a care plus between them. */
export default function Logo({ size = 32, onDark = false }) {
  return (
    <svg width={size} height={size} viewBox="6 4 54 56" aria-hidden="true" focusable="false">
      <circle cx="26" cy="32" r="18" fill={onDark ? "#2dd4bf" : "#0f766e"} />
      <circle cx="40" cy="32" r="18" fill="#f59e0b" fillOpacity=".92" />
      <path d="M33 24h4v6h6v4h-6v6h-4v-6h-6v-4h6z" fill="#fff" />
    </svg>
  );
}
