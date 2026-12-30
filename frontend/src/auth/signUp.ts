/** The hosted website is built with VITE_SIGN_UP=off. The API refuses new accounts there too. */
export const signUpOpen = (): boolean => import.meta.env.VITE_SIGN_UP !== "off";
