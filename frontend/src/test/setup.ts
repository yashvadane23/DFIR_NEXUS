import "@testing-library/jest-dom";

const memStorage: Record<string, string> = {};
Object.defineProperty(window, "localStorage", {
  writable: true,
  value: {
    getItem: (k: string) => memStorage[k] ?? null,
    setItem: (k: string, v: string) => {
      memStorage[k] = String(v);
    },
    removeItem: (k: string) => {
      delete memStorage[k];
    },
    clear: () => {
      Object.keys(memStorage).forEach((k) => delete memStorage[k]);
    },
  },
});

Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});

HTMLCanvasElement.prototype.getContext = (() => {
  return {
    clearRect: () => {},
    createRadialGradient: () => ({ addColorStop: () => {} }),
    fillRect: () => {},
    beginPath: () => {},
    arc: () => {},
    fill: () => {},
    moveTo: () => {},
    lineTo: () => {},
    stroke: () => {},
  };
}) as unknown as typeof HTMLCanvasElement.prototype.getContext;
