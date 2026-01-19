import { useEffect, useState } from "react";

export const useDelayedFlag = (active: boolean, delayMs = 200) => {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    let timer: number | null = null;
    if (active) {
      timer = window.setTimeout(() => setVisible(true), delayMs);
    } else {
      setVisible(false);
    }
    return () => {
      if (timer) window.clearTimeout(timer);
    };
  }, [active, delayMs]);

  return visible;
};

