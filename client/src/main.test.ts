import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const { createRoot, renderRoot } = vi.hoisted(() => {
  const renderRoot = vi.fn();

  return {
    createRoot: vi.fn(() => ({ render: renderRoot })),
    renderRoot,
  };
});

vi.mock('react-dom/client', () => ({ createRoot }));

describe('application entry point', () => {
  beforeEach(() => {
    vi.resetModules();
  });

  afterEach(() => {
    document.body.replaceChildren();
  });

  it('mounts the application into its root element', async () => {
    const root = document.createElement('div');
    root.id = 'root';
    document.body.append(root);

    await import('./main');

    expect(createRoot).toHaveBeenCalledExactlyOnceWith(root);
    expect(renderRoot).toHaveBeenCalledTimes(1);
  });

  it('rejects an invalid document without a root element', async () => {
    await expect(import('./main')).rejects.toThrow('Application root element is missing.');

    expect(createRoot).not.toHaveBeenCalled();
  });
});
