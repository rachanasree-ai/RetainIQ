import { type ReactNode, useCallback, useRef, useState } from "react";

import { ToastContext } from "./toast";

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState("");
  const timer = useRef(0);
  const show = useCallback((text: string) => {
    window.clearTimeout(timer.current);
    setMessage(text);
    timer.current = window.setTimeout(() => setMessage(""), 5000);
  }, []);

  return (
    <ToastContext value={show}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-4 bottom-6 z-20 text-center">
        {message && (
          <p className="inline-block rounded-md bg-ink px-4 py-3 font-medium text-surface">
            {message}
          </p>
        )}
      </div>
    </ToastContext>
  );
}
