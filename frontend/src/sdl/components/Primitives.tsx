import {cloneElement, createElement, useId, useState, type ComponentPropsWithoutRef, type ElementType, type HTMLAttributes, type ReactElement, type ReactNode} from 'react';
import './sdl.css';

const cx = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(' ');

export interface PageHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  context?: ReactNode;
  actions?: ReactNode;
  className?: string;
}

export function PageHeader({title, description, context, actions, className}: PageHeaderProps) {
  return <header className={cx('sdl-page-header', className)}>
    <div className="sdl-page-header__content">
      {context && <div className="sdl-page-header__context">{context}</div>}
      <h1 className="sdl-page-header__title">{title}</h1>
      {description && <p className="sdl-page-header__description">{description}</p>}
    </div>
    {actions && <div className="sdl-page-header__actions">{actions}</div>}
  </header>;
}

export type TextSize = 'caption' | 'footnote' | 'body' | 'body-strong' | 'callout' | 'title' | 'headline' | 'display';
export type TextTone = 'primary' | 'secondary' | 'tertiary' | 'accent' | 'positive' | 'negative' | 'warning';
export type TextWeight = 'regular' | 'medium' | 'strong' | 'bold';

type TextProps<T extends ElementType> = {
  as?: T;
  size?: TextSize;
  tone?: TextTone;
  weight?: TextWeight;
} & Omit<ComponentPropsWithoutRef<T>, 'as' | 'size' | 'color' | 'className'> & {
  className?: string;
};

export function Text<T extends ElementType = 'p'>({
  as,
  size = 'body',
  tone = 'primary',
  weight,
  className,
  ...props
}: TextProps<T>) {
  return createElement(as ?? 'p', {
    ...props,
    className: cx('sdl-text', `sdl-type-${size}`, className),
    'data-size': size,
    'data-tone': tone,
    'data-weight': weight,
  });
}

export type GridColumns = 1 | 2 | 3 | 4 | 'auto';
export type GridGap = 'compact' | 'regular' | 'spacious';
export type GridMinItem = 'compact' | 'regular' | 'wide';

export interface GridProps extends HTMLAttributes<HTMLDivElement> {
  columns?: GridColumns;
  gap?: GridGap;
  minItem?: GridMinItem;
}

export function Grid({columns = 'auto', gap = 'regular', minItem = 'regular', className, ...props}: GridProps) {
  return <div {...props} className={cx('sdl-grid', className)} data-columns={columns} data-gap={gap} data-min-item={minItem}/>;
}

export interface DataTableColumn<Row> {
  id: string;
  header: ReactNode;
  cell: (row: Row, index: number) => ReactNode;
  align?: 'left' | 'center' | 'right';
  className?: string;
}

export interface DataTableProps<Row> {
  caption: string;
  columns: readonly DataTableColumn<Row>[];
  rows: readonly Row[];
  rowKey: (row: Row, index: number) => string | number;
  density?: 'regular' | 'compact';
  emptyState?: ReactNode;
  className?: string;
  rowClassName?: (row: Row, index: number) => string | undefined;
}

export function DataTable<Row>({
  caption,
  columns,
  rows,
  rowKey,
  density = 'regular',
  emptyState = 'No data available.',
  className,
  rowClassName,
}: DataTableProps<Row>) {
  return <div className={cx('sdl-table-scroll', className)} role="region" aria-label={`${caption} table`} tabIndex={0}>
    <table className="sdl-table" data-density={density}>
      <caption className="sdl-sr-only">{caption}</caption>
      <thead><tr>{columns.map(column =>
        <th key={column.id} scope="col" className={column.className} data-align={column.align ?? 'left'}>{column.header}</th>
      )}</tr></thead>
      <tbody>
        {rows.length ? rows.map((row, index) =>
          <tr key={rowKey(row, index)} className={rowClassName?.(row, index)}>
            {columns.map(column =>
              <td key={column.id} className={column.className} data-align={column.align ?? 'left'}>{column.cell(row, index)}</td>
            )}
          </tr>
        ) : <tr><td className="sdl-table__empty" colSpan={Math.max(columns.length, 1)}>{emptyState}</td></tr>}
      </tbody>
    </table>
  </div>;
}

export interface ChartFrameProps {
  title: ReactNode;
  description?: ReactNode;
  plotLabel?: string;
  actions?: ReactNode;
  legend?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function ChartFrame({title, description, plotLabel, actions, legend, children, className}: ChartFrameProps) {
  const titleId = useId();
  const resolvedPlotLabel = plotLabel ?? (typeof title === 'string' ? `${title} chart` : 'Chart plot');
  return <section className={cx('sdl-chart', className)} aria-labelledby={titleId}>
    <header className="sdl-chart__head">
      <div className="sdl-chart__title">
        <h2 id={titleId}>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="sdl-chart__actions">{actions}</div>}
    </header>
    {legend && <div className="sdl-chart__legend" role="group" aria-label="Chart legend">{legend}</div>}
    <div className="sdl-chart__plot" role="group" aria-label={resolvedPlotLabel}>{children}</div>
  </section>;
}

export type PopoverSurfaceProps = HTMLAttributes<HTMLDivElement>;

/** Anchored surface styling only; the owning control manages open state and semantics. */
export function PopoverSurface({className, ...props}: PopoverSurfaceProps) {
  return <div {...props} className={cx('sdl-popover', className)}/>;
}

export interface TooltipProps {
  content: ReactNode;
  children: ReactElement<{ 'aria-describedby'?: string }>;
  placement?: 'top' | 'bottom' | 'left' | 'right';
  className?: string;
}

export function Tooltip({content, children, placement = 'top', className}: TooltipProps) {
  const id = useId();
  const [dismissed, setDismissed] = useState(false);
  const describedBy = [children.props['aria-describedby'], id].filter(Boolean).join(' ');
  return <span className={cx('sdl-tooltip', className)} data-placement={placement} data-dismissed={dismissed || undefined}
    onMouseEnter={() => setDismissed(false)} onFocus={() => setDismissed(false)}
    onKeyDown={event => {
      if (event.key !== 'Escape') return;
      event.stopPropagation();
      setDismissed(true);
    }}>
    {cloneElement(children, {'aria-describedby': describedBy})}
    <span id={id} role="tooltip" className="sdl-tooltip__content">{content}</span>
  </span>;
}

export interface SkeletonProps {
  lines?: number;
  label?: string;
  variant?: 'text' | 'block' | 'row';
  className?: string;
}

export function Skeleton({lines = 3, label = 'Loading content', variant = 'text', className}: SkeletonProps) {
  const count = Number.isFinite(lines) ? Math.max(1, Math.min(12, Math.floor(lines))) : 3;
  return <div className={cx('sdl-skeleton', className)} data-variant={variant} role="status" aria-label={label}>
    {Array.from({length: count}, (_, index) => <i key={index} aria-hidden="true"/>)}
  </div>;
}

export interface EmptyStateProps {
  title: ReactNode;
  description?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({title, description, icon, action, className}: EmptyStateProps) {
  const titleId = useId();
  return <section className={cx('sdl-empty-state', className)} aria-labelledby={titleId}>
    {icon && <span className="sdl-empty-state__icon" aria-hidden="true">{icon}</span>}
    <h2 id={titleId}>{title}</h2>
    {description && <p>{description}</p>}
    {action && <div className="sdl-empty-state__action">{action}</div>}
  </section>;
}
