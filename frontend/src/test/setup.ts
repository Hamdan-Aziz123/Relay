import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
});

// jsdom (the fake browser used by tests) has no ResizeObserver, but Radix
// components such as Checkbox measure themselves with it. Real browsers have
// it, so a do-nothing stand-in is enough for tests.
if (typeof globalThis.ResizeObserver === "undefined") {
  class ResizeObserverStub {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;
}

// Newer Node versions (22.x with --experimental-webstorage defaults, 25+) put
// their own `localStorage` global in place of jsdom's; without a storage file
// it is undefined. Tests (and the theme code) need a working one, so a small
// in-memory Storage is used whenever the real one is missing or broken.
function memoryStorage(): Storage {
  const data = new Map<string, string>();
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (key: string) => data.get(key) ?? null,
    key: (index: number) => Array.from(data.keys())[index] ?? null,
    removeItem: (key: string) => {
      data.delete(key);
    },
    setItem: (key: string, value: string) => {
      data.set(key, String(value));
    },
  };
}

for (const name of ["localStorage", "sessionStorage"] as const) {
  let usable = false;
  try {
    const storage = window[name];
    storage.setItem("__relay_test__", "1");
    storage.removeItem("__relay_test__");
    usable = true;
  } catch {
    usable = false;
  }
  if (!usable) {
    const storage = memoryStorage();
    Object.defineProperty(window, name, { value: storage, configurable: true, writable: true });
    Object.defineProperty(globalThis, name, { value: storage, configurable: true, writable: true });
  }
}
