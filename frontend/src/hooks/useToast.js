import { useEffect, useRef, useState } from "react";

export function useToast() {
  const [toast, setToast] = useState("");
  const timerRef = useRef(null);

  const show = (message) => {
    setToast(message);
    window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setToast(""), 3600);
  };

  useEffect(() => () => window.clearTimeout(timerRef.current), []);
  return { toast, show };
}
