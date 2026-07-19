// A custom Mol* color theme that colors atoms by an externally supplied
// per-residue property value (charge, hydrophobicity, ...). The active dataset
// lives in module state and is read when the theme is (re)applied, so switching
// properties just means updating the data and re-applying the theme.

import type { ColorTypeLocation } from 'molstar/lib/mol-geo/geometry/color-data';
import type { Location } from 'molstar/lib/mol-model/location';
import { StructureElement, StructureProperties as SP } from 'molstar/lib/mol-model/structure';
import { ColorTheme } from 'molstar/lib/mol-theme/color';
import type { ThemeDataContext } from 'molstar/lib/mol-theme/theme';
import { Color } from 'molstar/lib/mol-util/color';
import { ParamDefinition as PD } from 'molstar/lib/mol-util/param-definition';
import type { PropertyData } from '../api';

export const AAV_PROPERTY_THEME_NAME = 'aav-property';

const DEFAULT_COLOR = Color(0x808080);

// Perceptually-ordered stops (low -> high).
const SEQUENTIAL_STOPS = [0x2c7bb6, 0xffffbf, 0xd7191c].map((c) => Color(c));
const DIVERGING_STOPS = [0x2166ac, 0xf7f7f7, 0xb2182b].map((c) => Color(c));
// PyMOL Color_h ramp: hydrophilic (low) pale cyan -> hydrophobic (high) red.
const HYDROPHOBICITY_STOPS = [0xe5f7f7, 0xfc8888, 0xfe1010].map((c) => Color(c));
// APBS electrostatics: negative (low) red -> neutral white -> positive (high) blue.
const ELECTROSTATIC_STOPS = [0xb2182b, 0xf7f7f7, 0x2166ac].map((c) => Color(c));

const PALETTE_STOPS: Record<PropertyData['palette'], Color[]> = {
  sequential: SEQUENTIAL_STOPS,
  diverging: DIVERGING_STOPS,
  hydrophobicity: HYDROPHOBICITY_STOPS,
  electrostatic: ELECTROSTATIC_STOPS,
};

let currentData: PropertyData | null = null;

export function setActivePropertyData(data: PropertyData | null): void {
  currentData = data;
}

export function getActivePropertyData(): PropertyData | null {
  return currentData;
}

function interpolateStops(stops: Color[], t: number): Color {
  const clamped = Math.max(0, Math.min(1, t));
  const scaled = clamped * (stops.length - 1);
  const i = Math.min(Math.floor(scaled), stops.length - 2);
  return Color.interpolate(stops[i], stops[i + 1], scaled - i);
}

export function colorForValue(value: number, data: PropertyData): Color {
  const span = data.max - data.min || 1;
  const t = (value - data.min) / span;
  const stops = PALETTE_STOPS[data.palette] ?? SEQUENTIAL_STOPS;
  return interpolateStops(stops, t);
}

export const AavPropertyColorThemeProvider: ColorTheme.Provider<
  {},
  typeof AAV_PROPERTY_THEME_NAME,
  ColorTypeLocation
> = {
  name: AAV_PROPERTY_THEME_NAME,
  label: 'AAV Property',
  category: ColorTheme.Category.Misc,
  factory: (_ctx: ThemeDataContext, props: PD.Values<{}>): ColorTheme<{}, ColorTypeLocation> => {
    const data = currentData;

    const color = (location: Location, _isSecondary: boolean): Color => {
      if (data && StructureElement.Location.is(location)) {
        const chain = SP.chain.auth_asym_id(location);
        const seq = SP.residue.auth_seq_id(location);
        const value = data.values[chain]?.[String(seq)];
        if (value !== undefined) return colorForValue(value, data);
      }
      return DEFAULT_COLOR;
    };

    return {
      factory: AavPropertyColorThemeProvider.factory,
      granularity: 'group',
      color,
      props,
      description: 'Colors residues by an externally computed AAV surface property.',
    };
  },
  getParams: () => ({}),
  defaultValues: PD.getDefaultValues({}),
  isApplicable: (ctx: ThemeDataContext) => !!ctx.structure,
};
