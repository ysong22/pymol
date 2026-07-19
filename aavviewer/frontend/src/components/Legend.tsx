import { Color } from 'molstar/lib/mol-util/color';
import type { PropertyData } from '../api';
import { colorForValue } from '../viewer/propertyColorTheme';

const STOP_COUNT = 24;

function gradientCss(data: PropertyData): string {
  const stops: string[] = [];
  for (let i = 0; i <= STOP_COUNT; i++) {
    const t = i / STOP_COUNT;
    const value = data.min + t * (data.max - data.min);
    stops.push(`${Color.toStyle(colorForValue(value, data))} ${(t * 100).toFixed(1)}%`);
  }
  return `linear-gradient(to right, ${stops.join(', ')})`;
}

function fmt(v: number): string {
  if (Math.abs(v) >= 100 || v === 0) return v.toFixed(0);
  return v.toFixed(Math.abs(v) < 1 ? 2 : 1);
}

export function Legend({ data }: { data: PropertyData }) {
  const mid = (data.min + data.max) / 2;
  return (
    <div className="legend">
      <div className="legend-title">
        {data.label}
        {data.units ? <span className="legend-units"> ({data.units})</span> : null}
      </div>
      <div className="legend-bar" style={{ background: gradientCss(data) }} />
      <div className="legend-ticks">
        <span>{fmt(data.min)}</span>
        <span>{fmt(mid)}</span>
        <span>{fmt(data.max)}</span>
      </div>
    </div>
  );
}
