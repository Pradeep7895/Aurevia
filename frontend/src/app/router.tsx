import {
  BarChart3,
  BedDouble,
  Building2,
  CalendarCheck,
  CalendarDays,
  CreditCard,
  LayoutDashboard,
  LayoutGrid,
  MessageCircleQuestion,
  MessageSquareWarning,
  ScrollText,
  Settings,
  Sparkles,
  Star,
  TicketPercent,
  Users,
} from 'lucide-react'
import { lazy, Suspense, type ReactNode } from 'react'
import { createBrowserRouter } from 'react-router'

import { DashboardLayout, type NavEntry } from '@/app/DashboardLayout'
import { FullPageSpinner, RedirectIfAuthed, RequireRole } from '@/app/guards'
import { PublicLayout } from '@/app/PublicLayout'
import { ProfilePage } from '@/features/auth/pages/ProfilePage'
import { BRAND } from '@/lib/brand'
import {
  ForgotPasswordPage,
  ResetPasswordPage,
  VerifyEmailPage,
} from '@/features/auth/pages/RecoveryPages'
import { GoogleCallbackPage } from '@/features/auth/pages/GoogleCallbackPage'
import { SignInPage } from '@/features/auth/pages/SignInPage'
import { SignUpPage } from '@/features/auth/pages/SignUpPage'
import { HotelPage } from '@/features/hotel/HotelPage'
import { SearchPage } from '@/features/search/SearchPage'
import { HomePage } from '@/pages/HomePage'
import { NotFoundPage } from '@/pages/NotFoundPage'

// Guest booking pages and the dashboards are split into their own chunks.
const CheckoutPage = lazy(() =>
  import('@/features/booking/CheckoutPage').then((m) => ({ default: m.CheckoutPage })),
)
const MyBookingsPage = lazy(() =>
  import('@/features/booking/MyBookingsPage').then((m) => ({ default: m.MyBookingsPage })),
)
const BookingDetailPage = lazy(() =>
  import('@/features/booking/BookingDetailPage').then((m) => ({ default: m.BookingDetailPage })),
)
const WriteReviewPage = lazy(() =>
  import('@/features/booking/WriteReviewPage').then((m) => ({ default: m.WriteReviewPage })),
)
const WishlistPage = lazy(() =>
  import('@/features/wishlist/WishlistPage').then((m) => ({ default: m.WishlistPage })),
)
const AssistantPage = lazy(() =>
  import('@/features/chat/AssistantPage').then((m) => ({ default: m.AssistantPage })),
)
const NotificationsPage = lazy(() =>
  import('@/features/notifications/NotificationsPage').then((m) => ({
    default: m.NotificationsPage,
  })),
)

const HotelToday = lazy(() =>
  import('@/features/hotel-dashboard/TodayPage').then((m) => ({ default: m.TodayPage })),
)
const HotelBookings = lazy(() =>
  import('@/features/hotel-dashboard/BookingsPage').then((m) => ({ default: m.HotelBookingsPage })),
)
const HotelBookingDetail = lazy(() =>
  import('@/features/hotel-dashboard/BookingDeskPage').then((m) => ({
    default: m.BookingDeskPage,
  })),
)
const HotelGrid = lazy(() =>
  import('@/features/hotel-dashboard/RoomGridPage').then((m) => ({ default: m.RoomGridPage })),
)
const HotelRates = lazy(() =>
  import('@/features/hotel-dashboard/RatesPage').then((m) => ({ default: m.RatesPage })),
)
const HotelRooms = lazy(() =>
  import('@/features/hotel-dashboard/RoomsPage').then((m) => ({ default: m.RoomsPage })),
)
const HotelProperty = lazy(() =>
  import('@/features/hotel-dashboard/PropertyPage').then((m) => ({ default: m.PropertyPage })),
)
const HotelReviews = lazy(() =>
  import('@/features/hotel-dashboard/HotelReviewsPage').then((m) => ({
    default: m.HotelReviewsPage,
  })),
)
const HotelQuestions = lazy(() =>
  import('@/features/hotel-dashboard/QuestionsPage').then((m) => ({ default: m.QuestionsPage })),
)
const HotelDeals = lazy(() =>
  import('@/features/hotel-dashboard/DealsPage').then((m) => ({ default: m.DealsPage })),
)
const HotelEarnings = lazy(() =>
  import('@/features/hotel-dashboard/EarningsPage').then((m) => ({ default: m.EarningsPage })),
)

const AdminOverview = lazy(() =>
  import('@/features/admin/OverviewPage').then((m) => ({ default: m.OverviewPage })),
)
const AdminHotels = lazy(() =>
  import('@/features/admin/HotelsPage').then((m) => ({ default: m.AdminHotelsPage })),
)
const AdminHotelDetail = lazy(() =>
  import('@/features/admin/HotelDetailPage').then((m) => ({ default: m.AdminHotelDetailPage })),
)
const AdminUsers = lazy(() =>
  import('@/features/admin/UsersPage').then((m) => ({ default: m.UsersPage })),
)
const AdminBookings = lazy(() =>
  import('@/features/admin/BookingsPage').then((m) => ({ default: m.AdminBookingsPage })),
)
const AdminBookingDetail = lazy(() =>
  import('@/features/admin/BookingDetailPage').then((m) => ({ default: m.AdminBookingDetailPage })),
)
const AdminPayments = lazy(() =>
  import('@/features/admin/PaymentsPage').then((m) => ({ default: m.PaymentsPage })),
)
const AdminModeration = lazy(() =>
  import('@/features/admin/ModerationPage').then((m) => ({ default: m.ModerationPage })),
)
const AdminCoupons = lazy(() =>
  import('@/features/admin/CouponsPage').then((m) => ({ default: m.CouponsPage })),
)
const AdminSettings = lazy(() =>
  import('@/features/admin/SettingsPage').then((m) => ({ default: m.SettingsPage })),
)
const AdminAudit = lazy(() =>
  import('@/features/admin/AuditPage').then((m) => ({ default: m.AuditPage })),
)

const hotelNav: NavEntry[] = [
  { to: '/hotel', label: 'Today', icon: LayoutDashboard, end: true },
  { to: '/hotel/bookings', label: 'Bookings', icon: CalendarCheck },
  { to: '/hotel/grid', label: 'Room grid', icon: LayoutGrid },
  { to: '/hotel/rates', label: 'Rates calendar', icon: CalendarDays },
  { to: '/hotel/deals', label: 'Deals', icon: TicketPercent },
  { to: '/hotel/rooms', label: 'Rooms & plans', icon: BedDouble },
  { to: '/hotel/property', label: 'Property', icon: Building2 },
  { to: '/hotel/reviews', label: 'Reviews', icon: Star },
  { to: '/hotel/questions', label: 'Questions', icon: MessageCircleQuestion },
  { to: '/hotel/earnings', label: 'Earnings', icon: BarChart3 },
  { to: '/hotel/assistant', label: 'Assistant', icon: Sparkles },
]

const adminNav: NavEntry[] = [
  { to: '/admin', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/admin/hotels', label: 'Hotels', icon: Building2 },
  { to: '/admin/bookings', label: 'Bookings', icon: CalendarCheck },
  { to: '/admin/users', label: 'Users', icon: Users },
  { to: '/admin/payments', label: 'Payments', icon: CreditCard },
  { to: '/admin/moderation', label: 'Moderation', icon: MessageSquareWarning },
  { to: '/admin/coupons', label: 'Coupons', icon: TicketPercent },
  { to: '/admin/settings', label: 'Settings', icon: Settings },
  { to: '/admin/audit', label: 'Audit log', icon: ScrollText },
  { to: '/admin/assistant', label: 'Assistant', icon: Sparkles },
]

function S({ children }: { children: ReactNode }) {
  return <Suspense fallback={<FullPageSpinner />}>{children}</Suspense>
}

function guest(node: ReactNode) {
  return (
    <RequireRole roles={['guest']}>
      <S>{node}</S>
    </RequireRole>
  )
}

export const router = createBrowserRouter([
  {
    element: <PublicLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/search', element: <SearchPage /> },
      { path: '/hotels/:slug', element: <HotelPage /> },
      { path: '/checkout', element: guest(<CheckoutPage />) },
      { path: '/bookings', element: guest(<MyBookingsPage />) },
      { path: '/bookings/:code', element: guest(<BookingDetailPage />) },
      { path: '/bookings/:code/review', element: guest(<WriteReviewPage />) },
      { path: '/wishlist', element: guest(<WishlistPage />) },
      {
        path: '/assistant',
        element: (
          <S>
            <AssistantPage />
          </S>
        ),
      },
      {
        path: '/notifications',
        element: (
          <RequireRole roles={['guest', 'hotel', 'admin']}>
            <S>
              <NotificationsPage />
            </S>
          </RequireRole>
        ),
      },
      {
        path: '/profile',
        element: (
          <RequireRole roles={['guest', 'hotel', 'admin']}>
            <ProfilePage />
          </RequireRole>
        ),
      },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
  {
    path: '/signin',
    element: (
      <RedirectIfAuthed>
        <SignInPage />
      </RedirectIfAuthed>
    ),
  },
  {
    path: '/signup',
    element: (
      <RedirectIfAuthed>
        <SignUpPage />
      </RedirectIfAuthed>
    ),
  },
  {
    path: '/auth/google/callback',
    element: <GoogleCallbackPage />,
  },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  { path: '/verify-email', element: <VerifyEmailPage /> },
  {
    path: '/hotel',
    element: (
      <RequireRole roles={['hotel']}>
        <HotelShell />
      </RequireRole>
    ),
    children: [
      {
        index: true,
        element: (
          <S>
            <HotelToday />
          </S>
        ),
      },
      {
        path: 'bookings',
        element: (
          <S>
            <HotelBookings />
          </S>
        ),
      },
      {
        path: 'bookings/:code',
        element: (
          <S>
            <HotelBookingDetail />
          </S>
        ),
      },
      {
        path: 'grid',
        element: (
          <S>
            <HotelGrid />
          </S>
        ),
      },
      {
        path: 'rates',
        element: (
          <S>
            <HotelRates />
          </S>
        ),
      },
      {
        path: 'rooms',
        element: (
          <S>
            <HotelRooms />
          </S>
        ),
      },
      {
        path: 'property',
        element: (
          <S>
            <HotelProperty />
          </S>
        ),
      },
      {
        path: 'reviews',
        element: (
          <S>
            <HotelReviews />
          </S>
        ),
      },
      {
        path: 'questions',
        element: (
          <S>
            <HotelQuestions />
          </S>
        ),
      },
      {
        path: 'deals',
        element: (
          <S>
            <HotelDeals />
          </S>
        ),
      },
      {
        path: 'earnings',
        element: (
          <S>
            <HotelEarnings />
          </S>
        ),
      },
      {
        path: 'assistant',
        element: (
          <S>
            <AssistantPage />
          </S>
        ),
      },
    ],
  },
  {
    path: '/admin',
    element: (
      <RequireRole roles={['admin']}>
        <DashboardLayout title={BRAND.products.control.name} items={adminNav} />
      </RequireRole>
    ),
    children: [
      {
        index: true,
        element: (
          <S>
            <AdminOverview />
          </S>
        ),
      },
      {
        path: 'hotels',
        element: (
          <S>
            <AdminHotels />
          </S>
        ),
      },
      {
        path: 'hotels/:id',
        element: (
          <S>
            <AdminHotelDetail />
          </S>
        ),
      },
      {
        path: 'bookings',
        element: (
          <S>
            <AdminBookings />
          </S>
        ),
      },
      {
        path: 'bookings/:code',
        element: (
          <S>
            <AdminBookingDetail />
          </S>
        ),
      },
      {
        path: 'users',
        element: (
          <S>
            <AdminUsers />
          </S>
        ),
      },
      {
        path: 'payments',
        element: (
          <S>
            <AdminPayments />
          </S>
        ),
      },
      {
        path: 'moderation',
        element: (
          <S>
            <AdminModeration />
          </S>
        ),
      },
      {
        path: 'coupons',
        element: (
          <S>
            <AdminCoupons />
          </S>
        ),
      },
      {
        path: 'settings',
        element: (
          <S>
            <AdminSettings />
          </S>
        ),
      },
      {
        path: 'audit',
        element: (
          <S>
            <AdminAudit />
          </S>
        ),
      },
      {
        path: 'assistant',
        element: (
          <S>
            <AssistantPage />
          </S>
        ),
      },
    ],
  },
])

function HotelShell() {
  return <HotelDashboardLayout />
}

const HotelStatusBanner = lazy(() =>
  import('@/features/hotel-dashboard/StatusBanner').then((m) => ({ default: m.StatusBanner })),
)

function HotelDashboardLayout() {
  return (
    <DashboardLayout
      title={BRAND.products.partner.name}
      items={hotelNav}
      banner={
        <Suspense fallback={null}>
          <HotelStatusBanner />
        </Suspense>
      }
    />
  )
}
