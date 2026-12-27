import type { ComponentProps } from 'react'

import { Link, type LinkProps } from 'react-router'

import { cn } from '../../lib/cn'

type ButtonVariant = 'primary' | 'secondary'

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    'bg-accent text-on-accent not-aria-disabled:hover:bg-accent-strong disabled:bg-disabled disabled:text-on-disabled aria-disabled:bg-disabled aria-disabled:text-on-disabled',
  secondary:
    'border border-field bg-surface text-ink not-aria-disabled:hover:bg-sunken disabled:text-faint aria-disabled:text-faint',
}

const BASE_CLASSES =
  'inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-colors'

// ComponentProps includes `ref` (React 19 passes it to function components as a prop).
interface ButtonProps extends ComponentProps<'button'> {
  variant?: ButtonVariant
}

export function Button({ variant = 'primary', className, type = 'button', ...props }: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        BASE_CLASSES,
        'disabled:cursor-not-allowed aria-disabled:cursor-not-allowed',
        VARIANT_CLASSES[variant],
        className,
      )}
      {...props}
    />
  )
}

/** A link to another page that looks like a button. */
export function ButtonLink({ variant = 'primary', className, ...props }: LinkProps & { variant?: ButtonVariant }) {
  return <Link className={cn(BASE_CLASSES, VARIANT_CLASSES[variant], className)} {...props} />
}
