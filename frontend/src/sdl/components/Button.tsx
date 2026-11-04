import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import './sdl.css';

export type ButtonVariant = 'primary' | 'secondary' | 'tertiary' | 'destructive';
export type ControlSize = 'compact' | 'regular' | 'comfortable';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ControlSize;
  icon?: ReactNode;
  loading?: boolean;
  block?: boolean;
}

const cx = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(' ');

/** The only button. One `primary` per surface. */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'secondary', size = 'regular', icon, loading = false, block = false, className, children, disabled, type = 'button', ...rest }, ref) {
  return (
    <button ref={ref} type={type} disabled={disabled || loading} aria-busy={loading || undefined}
      className={cx('sdl-btn', `sdl-btn--${variant}`, `sdl-btn--${size}`, block && 'sdl-btn--block', className)} {...rest}>
      {loading ? <span className="sdl-spinner" aria-hidden="true" /> : icon}
      {children}
    </button>
  );
});

export interface IconButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  /** Required: announced to screen readers and shown as the tooltip. */
  label: string;
  icon: ReactNode;
  size?: ControlSize;
  /** Navigation icons (tab bar, rail) are 20px; everything else 16px. */
  nav?: boolean;
  pressed?: boolean;
}

/** Square icon-only button. Same heights as Button; 44px on touch. */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, icon, size = 'regular', nav = false, pressed, className, type = 'button', title, ...rest }, ref) {
  return (
    <button ref={ref} type={type} aria-label={label} title={title ?? label} aria-pressed={pressed}
      className={cx('sdl-btn', 'sdl-iconbtn', `sdl-btn--${size}`, nav && 'sdl-iconbtn--nav', className)} {...rest}>
      {icon}
    </button>
  );
});
