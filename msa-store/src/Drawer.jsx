// Khung bảng trượt bên phải dùng chung: luôn được mount để có hiệu ứng cả lúc mở lẫn lúc đóng.
export default function Drawer({ open, onClose, label, z = "z-50", className = "", children, ...rest }) {
  return (
    <div className={`fixed inset-0 ${z} ${open ? "" : "pointer-events-none"}`} inert={!open} aria-hidden={!open}>
      <button
        aria-label={`Đóng ${label.toLowerCase()}`}
        tabIndex={-1}
        onClick={onClose}
        className={`absolute inset-0 cursor-default bg-slate-900/40 transition-opacity duration-300 motion-reduce:transition-none ${open ? "opacity-100" : "opacity-0"}`}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={label}
        className={`absolute inset-y-0 right-0 flex w-full flex-col bg-page shadow-2xl shadow-slate-900/30 transition-transform duration-300 ease-[cubic-bezier(0.2,0.8,0.2,1)] motion-reduce:transition-none sm:w-[420px] ${
          open ? "translate-x-0" : "translate-x-full"
        } ${className}`}
        {...rest}
      >
        {children}
      </aside>
    </div>
  );
}
