import { createContext, use } from "react";

export const ToastContext = createContext<(message: string) => void>(() => {});

/** Shows a short message that confirms what just happened. */
export const useToast = () => use(ToastContext);
