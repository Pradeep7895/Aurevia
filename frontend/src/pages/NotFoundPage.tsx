import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { homePathFor, useAuthStore } from '@/stores/auth'

export function NotFoundPage() {
  const role = useAuthStore((s) => s.user?.role)
  return (
    <section className="mx-auto flex max-w-md flex-col items-center px-4 py-24 text-center">
      <p className="text-primary text-sm font-semibold">404</p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight">Page not found</h1>
      <p className="text-muted-foreground mt-3">The page you’re looking for doesn’t exist.</p>
      <Button asChild className="mt-8">
        <Link to={homePathFor(role)}>Back to home</Link>
      </Button>
    </section>
  )
}
