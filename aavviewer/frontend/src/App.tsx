import { useCallback, useEffect, useRef, useState } from 'react';
import {
  cifUrl,
  fetchAssemblyInfo,
  fetchProperty,
  fetchStructures,
  renderUrl,
  uploadStructure,
  volumeUrl,
  type Annotation,
  type AssemblyInfo,
  type PropertyData,
  type PropertyMeta,
  type StructureEntry,
} from './api';
import { ControlPanel } from './components/ControlPanel';
import { Legend } from './components/Legend';
import { MolstarViewer } from './components/MolstarViewer';
import type { AavViewer, AssemblyView, RepresentationType } from './viewer/aavViewer';
import './App.css';

/** Legend shown for the APBS electrostatic surface (matches PyMOL's red−/blue+). */
const ELECTRO_LEGEND: PropertyData = {
  id: '',
  property: 'apbs',
  label: 'APBS potential',
  units: 'kT/e',
  palette: 'electrostatic',
  min: -1,
  max: 1,
  values: {},
};

/** Map a stepper key + assembly metadata to a concrete viewer render spec. */
function viewForStep(info: AssemblyInfo | null, key: string): AssemblyView {
  const assemblyId = info?.fullAssemblyId ?? undefined;
  if (key === 'full') return { key, mode: 'assembly', assemblyId };
  if (key === 'pentamer') return { key, mode: 'assembly', assemblyId, limitCopies: 5 };
  return { key: 'monomer', mode: 'model' };
}

interface InitialView {
  id?: string;
  asm?: string;
  rep?: RepresentationType;
  prop?: string;
}

function readUrlState(): InitialView {
  const p = new URLSearchParams(window.location.search);
  return {
    id: p.get('id') ?? undefined,
    asm: p.get('asm') ?? undefined,
    rep: (p.get('rep') as RepresentationType) ?? undefined,
    prop: p.get('prop') ?? undefined,
  };
}

export default function App() {
  const viewerRef = useRef<AavViewer | null>(null);
  const [viewerReady, setViewerReady] = useState(false);
  const initial = useRef<InitialView>(readUrlState());

  const [structures, setStructures] = useState<StructureEntry[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const [assemblyInfo, setAssemblyInfo] = useState<AssemblyInfo | null>(null);
  const [assemblyKey, setAssemblyKey] = useState<string>('monomer');
  const [representation, setRepresentation] = useState<RepresentationType>(
    initial.current.rep ?? 'cartoon',
  );
  const [properties, setProperties] = useState<PropertyMeta[]>([]);
  const [propertyName, setPropertyName] = useState<string>(initial.current.prop ?? 'none');
  const [legendData, setLegendData] = useState<PropertyData | null>(null);
  const [electrostatics, setElectrostatics] = useState(false);
  const [annotations, setAnnotations] = useState<Annotation[]>([]);
  const [measureMode, setMeasureMode] = useState(false);
  const [advanced, setAdvanced] = useState(false);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [renderImg, setRenderImg] = useState<string | null>(null);
  const [renderLoading, setRenderLoading] = useState(false);
  const [renderError, setRenderError] = useState<string | null>(null);

  const onReady = useCallback((viewer: AavViewer) => {
    viewerRef.current = viewer;
    setViewerReady(true);
  }, []);

  // Load the structure catalog once.
  useEffect(() => {
    fetchStructures()
      .then((list) => {
        setStructures(list);
        const startId =
          initial.current.id && list.some((s) => s.id === initial.current.id)
            ? initial.current.id
            : list[0]?.id ?? '';
        setSelectedId(startId);
        const entry = list.find((s) => s.id === startId);
        if (entry?.properties) setProperties(entry.properties);
        setAnnotations(entry?.annotations ?? []);
      })
      .catch((e) => setStatus(`Failed to load structures: ${e.message}`));
  }, []);

  // Reapply the active property coloring after a structural rebuild.
  const reapplyProperty = useCallback(async () => {
    if (propertyName !== 'none' && legendData) {
      await viewerRef.current?.setProperty(legendData);
    }
  }, [propertyName, legendData]);

  // (Re)load whenever the selected structure changes and the viewer is ready.
  useEffect(() => {
    if (!viewerReady || !selectedId) return;
    let cancelled = false;
    (async () => {
      setBusy(true);
      setStatus('Loading structure…');
      try {
        const info = await fetchAssemblyInfo(selectedId);
        if (cancelled) return;
        setAssemblyInfo(info);
        const startKey =
          initial.current.asm && info.steps.some((s) => s.key === initial.current.asm)
            ? initial.current.asm
            : 'monomer';
        setAssemblyKey(startKey);
        await viewerRef.current!.loadStructure(
          cifUrl(selectedId),
          viewForStep(info, startKey),
        );
        // Apply an initial property from the shared URL, if any.
        if (initial.current.prop && initial.current.prop !== 'none') {
          const data = await fetchProperty(selectedId, initial.current.prop);
          if (cancelled) return;
          setLegendData(data);
          setPropertyName(initial.current.prop);
          await viewerRef.current!.setProperty(data);
        }
        initial.current = {}; // only honor URL params on first load
        setStatus('');
      } catch (e) {
        if (!cancelled) setStatus(`Error: ${(e as Error).message}`);
      } finally {
        if (!cancelled) setBusy(false);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [viewerReady, selectedId]);

  const handleSelectStructure = (id: string) => {
    setSelectedId(id);
    setPropertyName('none');
    setLegendData(null);
    const entry = structures.find((s) => s.id === id);
    setProperties(entry?.properties ?? []);
    setAnnotations(entry?.annotations ?? []);
    setElectrostatics(false);
  };

  const handleSelectAssembly = async (key: string) => {
    setAssemblyKey(key);
    setBusy(true);
    try {
      await viewerRef.current?.setAssembly(viewForStep(assemblyInfo, key));
      await reapplyProperty();
    } finally {
      setBusy(false);
    }
  };

  const handleSelectRepresentation = async (rep: RepresentationType) => {
    setRepresentation(rep);
    setBusy(true);
    try {
      await viewerRef.current?.setRepresentation(rep);
      await reapplyProperty();
    } finally {
      setBusy(false);
    }
  };

  const handleSelectProperty = async (name: string) => {
    setPropertyName(name);
    setBusy(true);
    setStatus(name === 'none' ? '' : 'Computing property…');
    try {
      if (name === 'none') {
        setLegendData(null);
        await viewerRef.current?.setProperty(null);
      } else {
        const data = await fetchProperty(selectedId, name);
        setLegendData(data);
        await viewerRef.current?.setProperty(data);
      }
      setStatus('');
    } catch (e) {
      setStatus(`Error: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async (file: File) => {
    setBusy(true);
    setStatus('Uploading…');
    try {
      const entry = await uploadStructure(file);
      const list = await fetchStructures();
      setStructures(list);
      handleSelectStructure(entry.id);
      setStatus('');
    } catch (e) {
      setStatus(`Upload error: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleElectrostatics = async (show: boolean) => {
    setElectrostatics(show);
    setBusy(true);
    setStatus(show ? 'Loading APBS potential…' : '');
    try {
      if (show) {
        await viewerRef.current?.loadElectrostatics(volumeUrl(selectedId, 'apbs'));
        setStatus('APBS surface: red − / white / blue + (±5 kT/e)');
      } else {
        await viewerRef.current?.disableElectrostatics();
        await reapplyProperty();
        setStatus('');
      }
    } catch (e) {
      setElectrostatics(false);
      setStatus(
        `No APBS volume for ${selectedId}. Add data/${selectedId}/volumes/apbs.dx. (${(e as Error).message})`,
      );
    } finally {
      setBusy(false);
    }
  };

  const handleFocusAnnotation = (a: Annotation) => {
    viewerRef.current?.focusResidues(a.chain, a.start, a.end);
    if (a.note) setStatus(a.note);
  };

  const handleToggleMeasure = (on: boolean) => {
    setMeasureMode(on);
    viewerRef.current?.setSelectionMode(on);
    // Measurement UI lives in Mol*'s advanced panel; reveal it in measure mode.
    if (on && !advanced) viewerRef.current?.setControlsVisible(true);
    setStatus(on ? 'Measure mode: pick atoms, then use the right-side panel to add measurements' : '');
  };

  const handleResetView = () => viewerRef.current?.resetView();

  // Ray-traced PyMOL render that mirrors the on-screen assembly, coloring, and camera.
  const handleRenderPymol = () => {
    if (!selectedId) return;

    // Coloring: APBS surface > active per-residue property > chain.
    let coloring: 'apbs' | 'property' | 'chain' = 'chain';
    let property: string | undefined;
    if (electrostatics) coloring = 'apbs';
    else if (propertyName !== 'none') {
      coloring = 'property';
      property = propertyName;
    }

    // APBS coloring needs a surface and only covers one VP -> force monomer.
    const rep = electrostatics ? 'surface' : representation;
    const wantAssembly = !electrostatics && assemblyKey !== 'monomer';
    const assemblyId = wantAssembly ? assemblyInfo?.fullAssemblyId ?? undefined : undefined;
    const copies = assemblyKey === 'pentamer' ? 5 : undefined;

    setRenderError(null);
    setRenderLoading(true);
    setRenderImg(
      renderUrl(selectedId, {
        representation: rep,
        coloring,
        property,
        assemblyId,
        copies,
        camera: viewerRef.current?.getCamera() ?? null,
      }),
    );
  };

  const handleCompare = () => {
    const p = new URLSearchParams({
      id: selectedId,
      asm: assemblyKey,
      rep: representation,
      prop: propertyName,
    });
    window.open(
      `${window.location.origin}${window.location.pathname}?${p.toString()}`,
      '_blank',
      'noopener',
    );
  };

  const handleToggleAdvanced = (show: boolean) => {
    setAdvanced(show);
    viewerRef.current?.setControlsVisible(show);
  };

  const handleShare = () => {
    const p = new URLSearchParams({
      id: selectedId,
      asm: assemblyKey,
      rep: representation,
      prop: propertyName,
    });
    const url = `${window.location.origin}${window.location.pathname}?${p.toString()}`;
    window.history.replaceState(null, '', url);
    navigator.clipboard?.writeText(url).then(
      () => setStatus('Link copied to clipboard'),
      () => setStatus(url),
    );
  };

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-title">
          <span className="app-title-main">AAV Viewer</span>
          <span className="app-title-sub">Interactive capsid surface properties</span>
        </div>
        {status ? <div className="app-status">{status}</div> : null}
      </header>
      <div className="app-body">
        <ControlPanel
          structures={structures}
          selectedId={selectedId}
          onSelectStructure={handleSelectStructure}
          steps={assemblyInfo?.steps ?? []}
          assemblyKey={assemblyKey}
          onSelectAssembly={handleSelectAssembly}
          representation={representation}
          onSelectRepresentation={handleSelectRepresentation}
          properties={properties}
          propertyName={propertyName}
          onSelectProperty={handleSelectProperty}
          electrostatics={electrostatics}
          onToggleElectrostatics={handleToggleElectrostatics}
          annotations={annotations}
          onFocusAnnotation={handleFocusAnnotation}
          measureMode={measureMode}
          onToggleMeasure={handleToggleMeasure}
          onResetView={handleResetView}
          onCompare={handleCompare}
          onRenderPymol={handleRenderPymol}
          advanced={advanced}
          onToggleAdvanced={handleToggleAdvanced}
          onUpload={handleUpload}
          onShare={handleShare}
          busy={busy}
        />
        <main className="viewer-area">
          <MolstarViewer onReady={onReady} />
          {electrostatics ? (
            <Legend data={ELECTRO_LEGEND} />
          ) : legendData ? (
            <Legend data={legendData} />
          ) : null}
        </main>
      </div>

      {renderImg ? (
        <div
          className="render-modal"
          onClick={() => {
            setRenderImg(null);
            setRenderLoading(false);
          }}
        >
          <div className="render-modal-body" onClick={(e) => e.stopPropagation()}>
            <div className="render-modal-head">
              <span>PyMOL ray-traced render {renderLoading ? '(rendering…)' : ''}</span>
              <button
                onClick={() => {
                  setRenderImg(null);
                  setRenderLoading(false);
                }}
              >
                ✕
              </button>
            </div>
            {renderLoading && !renderError ? (
              <div className="render-spinner">Ray tracing in PyMOL… (a few seconds)</div>
            ) : null}
            {renderError ? <div className="render-error">{renderError}</div> : null}
            <img
              src={renderImg}
              alt="PyMOL render"
              style={{ display: renderLoading || renderError ? 'none' : 'block' }}
              onLoad={() => setRenderLoading(false)}
              onError={() => {
                setRenderLoading(false);
                setRenderError(
                  'Render failed. Ensure PyMOL is installed and (for APBS) that data/<id>/volumes/apbs.dx exists.',
                );
              }}
            />
            {!renderLoading && !renderError ? (
              <a className="render-download" href={renderImg} download>
                Download PNG
              </a>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
}
