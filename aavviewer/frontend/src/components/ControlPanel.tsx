import { useRef } from 'react';
import type {
  Annotation,
  AssemblyStep,
  PropertyMeta,
  StructureEntry,
} from '../api';
import type { RepresentationType } from '../viewer/aavViewer';

const REPRESENTATIONS: { id: RepresentationType; label: string }[] = [
  { id: 'cartoon', label: 'Cartoon' },
  { id: 'surface', label: 'Surface' },
  { id: 'spacefill', label: 'Spacefill' },
];

interface ControlPanelProps {
  structures: StructureEntry[];
  selectedId: string;
  onSelectStructure: (id: string) => void;

  steps: AssemblyStep[];
  assemblyKey: string;
  onSelectAssembly: (key: string) => void;

  representation: RepresentationType;
  onSelectRepresentation: (rep: RepresentationType) => void;

  properties: PropertyMeta[];
  propertyName: string;
  onSelectProperty: (name: string) => void;

  electrostatics: boolean;
  onToggleElectrostatics: (show: boolean) => void;

  annotations: Annotation[];
  onFocusAnnotation: (a: Annotation) => void;

  measureMode: boolean;
  onToggleMeasure: (on: boolean) => void;
  onResetView: () => void;
  onCompare: () => void;
  onRenderPymol: () => void;

  advanced: boolean;
  onToggleAdvanced: (show: boolean) => void;

  onUpload: (file: File) => void;
  onShare: () => void;
  busy: boolean;
}

export function ControlPanel(props: ControlPanelProps) {
  const fileRef = useRef<HTMLInputElement>(null);

  return (
    <aside className="control-panel">
      <section className="cp-section">
        <label className="cp-label" htmlFor="cp-structure">Structure</label>
        <select
          id="cp-structure"
          value={props.selectedId}
          onChange={(e) => props.onSelectStructure(e.target.value)}
        >
          {props.structures.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label}
            </option>
          ))}
        </select>
      </section>

      <section className="cp-section">
        <span className="cp-label">Assembly</span>
        <div className="cp-stepper">
          {props.steps.map((s) => (
            <button
              key={s.key}
              className={s.key === props.assemblyKey ? 'active' : ''}
              onClick={() => props.onSelectAssembly(s.key)}
              title={`${s.copies} VP chain(s)`}
            >
              {s.label}
            </button>
          ))}
        </div>
      </section>

      <section className="cp-section">
        <span className="cp-label">Representation</span>
        <div className="cp-stepper">
          {REPRESENTATIONS.map((r) => (
            <button
              key={r.id}
              className={r.id === props.representation ? 'active' : ''}
              onClick={() => props.onSelectRepresentation(r.id)}
            >
              {r.label}
            </button>
          ))}
        </div>
      </section>

      <section className="cp-section">
        <label className="cp-label" htmlFor="cp-property">Color by property</label>
        <select
          id="cp-property"
          value={props.propertyName}
          onChange={(e) => props.onSelectProperty(e.target.value)}
        >
          <option value="none">None (by chain)</option>
          {props.properties.map((p) => (
            <option key={p.name} value={p.name}>
              {p.label}
            </option>
          ))}
        </select>
      </section>

      <section className="cp-section">
        <span className="cp-label">Electrostatics</span>
        <label className="cp-toggle">
          <input
            type="checkbox"
            checked={props.electrostatics}
            onChange={(e) => props.onToggleElectrostatics(e.target.checked)}
          />
          Color surface by APBS potential (red −, blue +)
        </label>
      </section>

      {props.annotations.length > 0 ? (
        <section className="cp-section">
          <span className="cp-label">Regions of interest</span>
          <div className="cp-annotations">
            {props.annotations.map((a) => (
              <button
                key={a.label}
                className="cp-annotation"
                title={a.note ?? `${a.chain} ${a.start}-${a.end}`}
                onClick={() => props.onFocusAnnotation(a)}
              >
                {a.label}
              </button>
            ))}
          </div>
        </section>
      ) : null}

      <section className="cp-section">
        <span className="cp-label">Tools</span>
        <label className="cp-toggle">
          <input
            type="checkbox"
            checked={props.measureMode}
            onChange={(e) => props.onToggleMeasure(e.target.checked)}
          />
          Measure mode (pick atoms)
        </label>
        <div className="cp-stepper">
          <button onClick={props.onResetView}>Reset view</button>
          <button onClick={props.onCompare}>Compare ↗</button>
        </div>
        <button className="cp-render-btn" onClick={props.onRenderPymol}>
          Render in PyMOL (ray-traced)
        </button>
      </section>

      <section className="cp-section cp-actions">
        <button onClick={() => fileRef.current?.click()}>Upload structure</button>
        <input
          ref={fileRef}
          type="file"
          accept=".cif,.pdb,.ent,.mmcif"
          style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) props.onUpload(f);
            e.target.value = '';
          }}
        />
        <button onClick={props.onShare}>Copy shareable link</button>
        <label className="cp-toggle">
          <input
            type="checkbox"
            checked={props.advanced}
            onChange={(e) => props.onToggleAdvanced(e.target.checked)}
          />
          Advanced (Mol*) controls
        </label>
      </section>

      {props.busy ? <div className="cp-busy">Working…</div> : null}
    </aside>
  );
}
