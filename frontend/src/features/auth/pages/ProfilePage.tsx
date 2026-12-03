import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

import { Field } from '@/components/form'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { GoogleSignInButton } from '@/features/auth/GoogleSignInButton'
import type { Me } from '@/features/auth/types'
import { apiFetch, errorMessage } from '@/lib/api'
import { useAuthStore } from '@/stores/auth'

const profileSchema = z.object({
  full_name: z.string().trim().min(2, 'Enter your name'),
  phone: z
    .string()
    .trim()
    .regex(/^\+?[0-9\s-]{10,17}$/, 'Enter a valid phone number')
    .or(z.literal('')),
  floor: z.string(),
  meal: z.string(),
  diet: z.string(),
})

const passwordSchema = z.object({
  current_password: z.string().min(1, 'Enter your current password'),
  new_password: z
    .string()
    .min(8, 'At least 8 characters')
    .regex(/[A-Za-z]/, 'Include a letter')
    .regex(/[0-9]/, 'Include a number'),
})

export function ProfilePage() {
  const { user, setUser } = useAuthStore()
  const prefs = (user?.preferences ?? {}) as Record<string, string>
  const profile = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    values: {
      full_name: user?.full_name ?? '',
      phone: user?.phone ?? '',
      floor: prefs.floor ?? '',
      meal: prefs.meal ?? '',
      diet: prefs.diet ?? '',
    },
  })
  const pw = useForm<z.infer<typeof passwordSchema>>({ resolver: zodResolver(passwordSchema) })

  if (!user) return null

  const saveProfile = async (v: z.infer<typeof profileSchema>) => {
    try {
      const me = await apiFetch<Me>('/api/v1/me', {
        method: 'PATCH',
        body: {
          full_name: v.full_name,
          phone: v.phone || null,
          preferences: { floor: v.floor, meal: v.meal, diet: v.diet },
        },
      })
      setUser(me)
      toast.success('Profile saved')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  const changePassword = async (v: z.infer<typeof passwordSchema>) => {
    try {
      await apiFetch('/api/v1/me/change-password', { method: 'POST', body: v })
      pw.reset()
      toast.success('Password changed')
    } catch (e) {
      toast.error(errorMessage(e))
    }
  }

  return (
    <div className="mx-auto grid max-w-3xl gap-6 px-4 py-10 sm:px-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Profile</h1>
        <p className="text-muted-foreground text-sm">{user.email}</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Personal details</CardTitle>
          <CardDescription>Used to prefill your bookings.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={profile.handleSubmit(saveProfile)} className="grid gap-4" noValidate>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                label="Full name"
                htmlFor="full_name"
                error={profile.formState.errors.full_name?.message}
              >
                <Input id="full_name" {...profile.register('full_name')} />
              </Field>
              <Field label="Phone" htmlFor="phone" error={profile.formState.errors.phone?.message}>
                <Input id="phone" type="tel" {...profile.register('phone')} />
              </Field>
            </div>
            {user.role === 'guest' ? (
              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Preferred floor" htmlFor="floor">
                  <Select
                    value={profile.watch('floor') || 'none'}
                    onValueChange={(val) =>
                      profile.setValue('floor', val === 'none' ? '' : val, { shouldDirty: true })
                    }
                  >
                    <SelectTrigger id="floor" className="h-10 w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent position="popper" align="start">
                      <SelectItem value="none">No preference</SelectItem>
                      <SelectItem value="lower">Lower floors</SelectItem>
                      <SelectItem value="middle">Middle floors</SelectItem>
                      <SelectItem value="upper">Upper floors</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Meal plan" htmlFor="meal">
                  <Select
                    value={profile.watch('meal') || 'none'}
                    onValueChange={(val) =>
                      profile.setValue('meal', val === 'none' ? '' : val, { shouldDirty: true })
                    }
                  >
                    <SelectTrigger id="meal" className="h-10 w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent position="popper" align="start">
                      <SelectItem value="none">No preference</SelectItem>
                      <SelectItem value="EP">Room only</SelectItem>
                      <SelectItem value="CP">Breakfast</SelectItem>
                      <SelectItem value="MAP">Breakfast + dinner</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
                <Field label="Food preference" htmlFor="diet">
                  <Select
                    value={profile.watch('diet') || 'none'}
                    onValueChange={(val) =>
                      profile.setValue('diet', val === 'none' ? '' : val, { shouldDirty: true })
                    }
                  >
                    <SelectTrigger id="diet" className="h-10 w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent position="popper" align="start">
                      <SelectItem value="none">Any</SelectItem>
                      <SelectItem value="veg">Vegetarian</SelectItem>
                      <SelectItem value="non_veg">Non-vegetarian</SelectItem>
                      <SelectItem value="jain">Jain</SelectItem>
                      <SelectItem value="vegan">Vegan</SelectItem>
                    </SelectContent>
                  </Select>
                </Field>
              </div>
            ) : null}
            <div>
              <Button type="submit" disabled={profile.formState.isSubmitting}>
                {profile.formState.isSubmitting ? <Loader2 className="animate-spin" /> : null}
                Save changes
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>Connected accounts</CardTitle>
          <CardDescription>
            {user.google_linked
              ? 'Google Sign-In is linked to this account.'
              : 'Link your Google account for one-click sign-in.'}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {user.google_linked ? (
            <div className="bg-muted/40 inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm">
              <span className="size-2 rounded-full bg-emerald-500" />
              <span>Linked with Google ({user.email})</span>
            </div>
          ) : (
            <div className="max-w-xs">
              <GoogleSignInButton intent="link" next="/profile" label="Link Google account" />
            </div>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>
            {user.has_password === false ? 'Password not set' : 'Change password'}
          </CardTitle>
          {user.has_password === false ? (
            <CardDescription>
              This account signs in via Google. Use Forgot password on the sign-in page anytime if
              you also want a local password.
            </CardDescription>
          ) : null}
        </CardHeader>
        <CardContent>
          <form
            onSubmit={pw.handleSubmit(changePassword)}
            className="grid gap-4 sm:grid-cols-2"
            noValidate
          >
            <Field
              label="Current password"
              htmlFor="current_password"
              error={pw.formState.errors.current_password?.message}
            >
              <Input
                id="current_password"
                type="password"
                autoComplete="current-password"
                {...pw.register('current_password')}
              />
            </Field>
            <Field
              label="New password"
              htmlFor="new_password"
              error={pw.formState.errors.new_password?.message}
            >
              <Input
                id="new_password"
                type="password"
                autoComplete="new-password"
                {...pw.register('new_password')}
              />
            </Field>
            <div>
              <Button type="submit" variant="outline" disabled={pw.formState.isSubmitting}>
                Update password
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  )
}
