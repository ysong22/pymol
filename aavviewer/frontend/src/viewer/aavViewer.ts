// High-level controller around the Mol* plugin, exposing the operations the
// AAV Viewer UI needs: load a structure/assembly, switch representation, color
// by a property, load an APBS volume, and capture/restore view state.

import { Viewer } from 'molstar/lib/apps/viewer/app';
import { QueryContext, StructureSelection } from 'molstar/lib/mol-model/structure';
import type { Structure } from 'molstar/lib/mol-model/structure';
import type { PluginUIContext } from 'molstar/lib/mol-plugin-ui/context';
import { PluginCommands } from 'molstar/lib/mol-plugin/commands';
import { MolScriptBuilder as MS } from 'molstar/lib/mol-script/language/builder';
import { compile } from 'molstar/lib/mol-script/runtime/query/compiler';
import type { StateObjectSelector } from 'molstar/lib/mol-state';
import { Color } from 'molstar/lib/mol-util/color';
import type { PropertyData } from '../api';
import {
  AAV_PROPERTY_THEME_NAME,
  AavPropertyColorThemeProvider,
  setActivePropertyData,
} from './propertyColorTheme';

export type RepresentationType = 'cartoon' | 'surface' | 'spacefill';

/**
 * How the stepper renders a structure. We always build the native biological
 * assembly (Mol* generates the correct 60-mer for any deposition); `limitCopies`
 * then restricts how many of the symmetry copies are shown (1 / 5 / 60), rather
 * than rewriting files or slicing operators server-side.
 */
export interface AssemblyView {
  key: string;
  mode: 'model' | 'assembly';
  assemblyId?: string;
  limitCopies?: number;
}

const DEFAULT_VIEW: AssemblyView = { key: 'monomer', mode: 'model' };

const REP_MAP: Record<RepresentationType, string> = {
  cartoon: 'cartoon',
  surface: 'gaussian-surface',
  spacefill: 'spacefill',
};

const DEFAULT_COLOR_THEME = 'chain-id';

export class AavViewer {
  private viewer: Viewer;
  private modelRef?: StateObjectSelector;
  private url?: string;
  private view: AssemblyView = DEFAULT_VIEW;
  private representation: RepresentationType = 'cartoon';
  private propertyActive = false;
  private electrostaticUrl?: string;
  /** Electrostatic color ramp half-range in kT/e (domain is [-r, +r]). */
  private electrostaticRange = 1;

  constructor(viewer: Viewer) {
    this.viewer = viewer;
    this.plugin.representation.structure.themes.colorThemeRegistry.add(
      AavPropertyColorThemeProvider,
    );
  }

  get plugin(): PluginUIContext {
    return this.viewer.plugin;
  }

  /** Load a structure from a URL and render it with the current settings. */
  async loadStructure(url: string, view: AssemblyView = DEFAULT_VIEW): Promise<void> {
    this.url = url;
    this.view = view;
    this.propertyActive = false;
    this.electrostaticUrl = undefined;
    setActivePropertyData(null);
    await this.render();
  }

  async setAssembly(view: AssemblyView): Promise<void> {
    if (view.key === this.view.key) return;
    this.view = view;
    await this.render();
  }

  async setRepresentation(rep: RepresentationType): Promise<void> {
    if (rep === this.representation) return;
    this.representation = rep;
    await this.render();
  }

  /** Color residues by a property, or pass null to revert to the default. */
  async setProperty(data: PropertyData | null): Promise<void> {
    setActivePropertyData(data);
    this.propertyActive = !!data;
    const theme = data ? AAV_PROPERTY_THEME_NAME : DEFAULT_COLOR_THEME;
    for (const s of this.plugin.managers.structure.hierarchy.current.structures) {
      await this.plugin.managers.structure.component.updateRepresentationsTheme(
        s.components,
        // The custom "aav-property" theme is registered at runtime and isn't in
        // Mol*'s built-in theme-name union, so the params are cast.
        { color: theme } as unknown as Parameters<
          typeof this.plugin.managers.structure.component.updateRepresentationsTheme
        >[1],
      );
    }
  }

  /** Rebuild the current structure (clears any overlaid volume). */
  async reload(): Promise<void> {
    await this.render();
  }

  /**
   * Color the molecular surface by an APBS electrostatic potential (.dx):
   * red = negative, white = neutral, blue = positive (kT/e). This is the
   * standard electrostatic-surface view. Re-renders so the surface component
   * is (re)built with the external-volume color theme.
   */
  async loadElectrostatics(url: string, range = 1): Promise<void> {
    this.electrostaticUrl = url;
    this.electrostaticRange = range;
    await this.render();
  }

  /** Remove the electrostatic surface and revert to the normal representation. */
  async disableElectrostatics(): Promise<void> {
    if (!this.electrostaticUrl) return;
    this.electrostaticUrl = undefined;
    await this.render();
  }

  private async addElectrostaticSurface(component: StateObjectSelector): Promise<void> {
    const vdata = await this.plugin.builders.data.download(
      { url: this.electrostaticUrl!, isBinary: false },
      { state: { isGhost: true } },
    );
    const provider = this.plugin.dataFormats.get('dx');
    if (!provider) throw new Error('DX volume format is not registered');
    const parsed = (await provider.parse(this.plugin, vdata)) as {
      volume: StateObjectSelector;
    };
    const volume = parsed.volume;
    // APBS/PyMOL convention: negative potential red, positive blue. The +/-1
    // kT/e ramp matches the reference PyMOL display (its legend is -1..+1).
    const redWhiteBlue = [
      [Color(0xb2182b), 0],
      [Color(0xf7f7f7), 0.5],
      [Color(0x2166ac), 1],
    ];
    await this.plugin.builders.structure.representation.addRepresentation(
      component,
      {
        // Solvent-excluded surface (like PyMOL's "surface"), not the blobby
        // gaussian surface, so the electrostatics read the same way.
        type: 'molecular-surface',
        typeParams: {
          // Finer mesh + 1.4 A water probe + denser probe sampling => smoother
          // Connolly-style surface closer to PyMOL's high surface_quality.
          resolution: 0.4,
          probeRadius: 1.4,
          probePositions: 72,
        },
        color: 'external-volume',
        colorParams: {
          volume: { ref: volume.ref, getValue: () => volume.data },
          coloring: {
            name: 'absolute-value',
            params: {
              domain: { name: 'custom', params: [this.electrostaticRange * -1, this.electrostaticRange] },
              list: { kind: 'interpolate', colors: redWhiteBlue },
            },
          },
          // Smooth per-pixel interpolation across the surface, like PyMOL.
          usePalette: true,
        },
      } as unknown as Parameters<
        typeof this.plugin.builders.structure.representation.addRepresentation
      >[1],
    );
  }

  getState() {
    return {
      url: this.url,
      assemblyKey: this.view.key,
      representation: this.representation,
    };
  }

  /** Current camera as plain arrays, for reproducing the view in PyMOL. */
  getCamera(): { position: number[]; target: number[]; up: number[]; radius: number } | null {
    const cam = this.plugin.canvas3d?.camera;
    if (!cam) return null;
    const s = cam.getSnapshot();
    return {
      position: [s.position[0], s.position[1], s.position[2]],
      target: [s.target[0], s.target[1], s.target[2]],
      up: [s.up[0], s.up[1], s.up[2]],
      radius: s.radius,
    };
  }

  setControlsVisible(show: boolean): void {
    this.plugin.layout.setProps({ showControls: show });
  }

  resetView(): void {
    PluginCommands.Camera.Reset(this.plugin, {});
  }

  /** Toggle atom-selection mode so users can pick atoms for measurements. */
  setSelectionMode(on: boolean): void {
    this.plugin.selectionMode = on;
  }

  private currentStructureData(): Structure | undefined {
    const s = this.plugin.managers.structure.hierarchy.current.structures[0];
    return s?.cell.obj?.data;
  }

  /** Focus the camera on a residue range (used by annotation hotspots). */
  focusResidues(chain: string, start: number, end: number): void {
    const structure = this.currentStructureData();
    if (!structure) return;
    const expr = MS.struct.generator.atomGroups({
      'chain-test': MS.core.rel.eq([MS.ammp('auth_asym_id'), chain]),
      'residue-test': MS.core.rel.inRange([MS.ammp('auth_seq_id'), start, end]),
    });
    const sel = compile<StructureSelection>(expr)(new QueryContext(structure));
    const loci = StructureSelection.toLociWithSourceUnits(sel);
    this.plugin.managers.camera.focusLoci(loci);
    this.plugin.managers.interactivity.lociHighlights.highlightOnly({ loci });
  }

  /** Distinct assembly-operator names in generation order (1 per symmetry copy). */
  private operatorNames(structure: Structure): string[] {
    const names: string[] = [];
    const seen = new Set<string>();
    for (const unit of structure.units) {
      const n = unit.conformation.operator.name;
      if (!seen.has(n)) {
        seen.add(n);
        names.push(n);
      }
    }
    return names;
  }

  /** Expression selecting only the chains generated by the first `k` copies. */
  private copySubsetExpression(names: string[]) {
    const opProp = MS.struct.atomProperty.core.operatorName();
    return MS.struct.generator.atomGroups({
      'chain-test':
        names.length > 1
          ? MS.core.set.has([MS.core.type.set(names), opProp])
          : MS.core.rel.eq([opProp, names[0]]),
    });
  }

  private async render(): Promise<void> {
    const url = this.url;
    if (!url) return;

    await this.plugin.clear();

    const data = await this.plugin.builders.data.download(
      { url, isBinary: false },
      { state: { isGhost: false } },
    );
    const trajectory = await this.plugin.builders.structure.parseTrajectory(data, 'mmcif');
    this.modelRef = await this.plugin.builders.structure.createModel(trajectory);

    const structureParams =
      this.view.mode === 'model' || !this.view.assemblyId
        ? { name: 'model' as const, params: {} }
        : { name: 'assembly' as const, params: { id: this.view.assemblyId } };
    const structure = await this.plugin.builders.structure.createStructure(
      this.modelRef,
      structureParams,
    );

    // Full capsid -> show every copy; partial views -> select the first N copies.
    let component: StateObjectSelector | undefined | null;
    const limit = this.view.limitCopies;
    if (limit) {
      const structData = structure.data as Structure | undefined;
      const names = structData ? this.operatorNames(structData) : [];
      if (names.length > limit) {
        const expr = this.copySubsetExpression(names.slice(0, limit));
        component = await this.plugin.builders.structure.tryCreateComponentFromExpression(
          structure,
          expr,
          'aav-copies',
        );
      }
    }
    if (!component) {
      component = await this.plugin.builders.structure.tryCreateComponentStatic(
        structure,
        'polymer',
      );
    }

    // Electrostatic surface replaces the normal representation for this render.
    if (this.electrostaticUrl && component) {
      await this.addElectrostaticSurface(component);
      PluginCommands.Camera.Reset(this.plugin, {});
      return;
    }

    if (component) {
      await this.plugin.builders.structure.representation.addRepresentation(
        component,
        // Cast: type is a valid representation key and color may be our custom
        // runtime-registered theme, neither of which the literal-union overload
        // accepts as a plain string.
        {
          type: REP_MAP[this.representation],
          color: this.propertyActive ? AAV_PROPERTY_THEME_NAME : DEFAULT_COLOR_THEME,
        } as unknown as Parameters<
          typeof this.plugin.builders.structure.representation.addRepresentation
        >[1],
      );
    }

    PluginCommands.Camera.Reset(this.plugin, {});
  }
}
