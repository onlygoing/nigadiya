export default function Logo() {
  return (
    <svg
      className="brand-mark"
      viewBox="0 0 40 40"
      role="img"
      aria-label="Логотип сервиса проверки комплекта"
    >
      <rect width="40" height="40" fill="#312F2C" />
      <path d="M10 7h13l7 7v19H10z" fill="#FAFAFA" />
      <path d="M23 7v7h7" fill="#DAD7D1" />
      <rect x="14" y="18" width="11" height="2" fill="#312F2C" />
      <rect x="14" y="23" width="8" height="2" fill="#312F2C" />
      <circle cx="28" cy="27" r="5" fill="none" stroke="#312F2C" strokeWidth="2" />
      <path d="M31.6 30.6 36 35" stroke="#312F2C" strokeWidth="2" strokeLinecap="square" />
    </svg>
  );
}
