import { useEffect, useRef } from 'react';
import 'molstar/build/viewer/molstar.css';
import { Viewer } from 'molstar/lib/apps/viewer/app';
import { AavViewer } from '../viewer/aavViewer';

interface MolstarViewerProps {
  /** Called once the Mol* plugin is ready, with the AAV controller. */
  onReady: (viewer: AavViewer) => void;
}

/**
 * Mounts the Mol* viewer with its default control panels hidden (a clean
 * viewport for non-experts) and hands an AavViewer controller to the parent.
 */
export function MolstarViewer({ onReady }: MolstarViewerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);

  useEffect(() => {
    if (initialized.current || !containerRef.current) return;
    initialized.current = true;
    let disposed = false;
    let plugin: Viewer | null = null;

    (async () => {
      const viewer = await Viewer.create(containerRef.current!, {
        layoutIsExpanded: false,
        layoutShowControls: false,
        layoutShowSequence: false,
        layoutShowLog: false,
        viewportShowExpand: true,
        viewportShowSelectionMode: true,
      });
      if (disposed) {
        viewer.plugin.dispose();
        return;
      }
      plugin = viewer;
      onReady(new AavViewer(viewer));
    })();

    return () => {
      disposed = true;
      plugin?.plugin.dispose();
      plugin = null;
      initialized.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <div ref={containerRef} style={{ position: 'absolute', inset: 0 }} />;
}
