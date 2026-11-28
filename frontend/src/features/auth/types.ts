export type Role = 'guest' | 'hotel' | 'admin'
export type HotelStatus = 'draft' | 'pending' | 'approved' | 'rejected' | 'suspended'

export interface HotelSummary {
  id: string
  name: string
  slug: string
  status: HotelStatus
  rejection_reason: string | null
}

export interface Me {
  id: string
  email: string
  full_name: string
  phone: string | null
  role: Role
  status: 'active' | 'suspended'
  email_verified: boolean
  auth_provider?: string
  has_password?: boolean
  google_linked?: boolean
  avatar_url: string | null
  preferences: Record<string, unknown>
  loyalty_points: number
  created_at: string
  hotel: HotelSummary | null
}

export interface AuthResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: Me
}
