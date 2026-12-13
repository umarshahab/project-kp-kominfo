import { useState, useEffect } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, EyeOff, ArrowRight, ArrowLeft, AlertCircle, ShieldAlert, Clock } from 'lucide-react'
import { useAuthStore } from '@/store/useAuthStore'
import { DumaiLogo } from '@/components/layout/DumaiBrand'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'

const loginSchema = z.object({
  email: z.string().min(1, 'Email wajib diisi').email('Format email tidak valid'),
  password: z.string().min(1, 'Kata sandi wajib diisi'),
})

function formatCountdown(totalSeconds) {
  const secs = Math.max(0, Math.floor(totalSeconds || 0))
  const hours = Math.floor(secs / 3600)
  const minutes = Math.floor((secs % 3600) / 60)
  const remSeconds = secs % 60
  if (hours > 0) {
    return `${hours}j ${String(minutes).padStart(2, '0')}m ${String(remSeconds).padStart(2, '0')}d`
  }
  return `${String(minutes).padStart(2, '0')}:${String(remSeconds).padStart(2, '0')}`
}

export function LoginPage() {
  const [showPassword, setShowPassword] = useState(false)
  const [forgotModalOpen, setForgotModalOpen] = useState(false)
  const [forgotEmail, setForgotEmail] = useState('')
  const [forgotSuccess, setForgotSuccess] = useState(false)
  const [remainingSeconds, setRemainingSeconds] = useState(0)
  const [blockedEmail, setBlockedEmail] = useState('')

  const { user, isAuthenticated, login, isLoggingIn, error, loginMeta, clearError } = useAuthStore()
  const navigate = useNavigate()
  const location = useLocation()

  const from = location.state?.from?.pathname || '/'

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate(from, { replace: true })
    }
  }, [isAuthenticated, user, navigate, from])

  useEffect(() => {
    if (!loginMeta?.retryAfterSeconds) {
      setRemainingSeconds(0)
      return undefined
    }
    const initial = Math.max(0, Math.ceil(loginMeta.retryAfterSeconds))
    setRemainingSeconds(initial)

    const timer = window.setInterval(() => {
      setRemainingSeconds((prev) => {
        if (prev <= 1) {
          window.clearInterval(timer)
          return 0
        }
        return prev - 1
      })
    }, 1000)

    return () => window.clearInterval(timer)
  }, [loginMeta])

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: '',
      password: '',
    },
  })

  const watchedEmail = (watch('email') || '').trim().toLowerCase()
  const isSameBlockedEmail = Boolean(blockedEmail && watchedEmail === blockedEmail)
  const isAccountLocked = Boolean(isSameBlockedEmail && loginMeta?.locked && remainingSeconds > 0)
  const isInCooldown = Boolean(isSameBlockedEmail && loginMeta?.cooldown && remainingSeconds > 0)
  const isLoginTemporarilyBlocked = isAccountLocked || isInCooldown

  const onSubmit = async (data) => {
    const normalizedEmail = (data.email || '').trim().toLowerCase()
    clearError()
    const result = await login(data.email, data.password)
    if (result.success) {
      setBlockedEmail('')
      setRemainingSeconds(0)
      navigate(from, { replace: true })
    } else if (result.meta?.locked || result.meta?.cooldown) {
      setBlockedEmail(normalizedEmail)
    }
  }

  const handleForgotPassword = (e) => {
    e.preventDefault()
    setForgotSuccess(true)
    setTimeout(() => {
      setForgotSuccess(false)
      setForgotModalOpen(false)
    }, 2000)
  }

  return (
    <main className="min-h-screen bg-surface-bg flex flex-col justify-center items-center p-4 relative">
      {/* Background soft ambient accents */}
      <div className="absolute top-0 left-1/2 -translate-x-1/2 w-full max-w-4xl h-72 bg-gradient-to-b from-blue-100/50 to-transparent pointer-events-none" />

      {/* Main Login Card */}
      <div className="w-full max-w-md bg-white rounded-2xl shadow-xl border border-gray-100 p-8 sm:p-10 relative z-10">
        {/* Top Logo & Title */}
        <div className="flex flex-col items-center text-center mb-8">
          <DumaiLogo className="w-16 h-16 mb-4" />
          <h1 className="text-2xl font-bold text-gray-900 tracking-tight">Login SI TUAH</h1>
          <p className="text-xs text-gray-500 mt-1 max-w-xs leading-relaxed">
            Sistem Informasi Terpadu untuk Analitik dan Hasil
          </p>
          <div className="mt-2 text-[11px] font-semibold text-primary tracking-wide">
            KOTA DUMAI
          </div>
        </div>

        {/* Global Error / Lockout Banner */}
        {error && (
          <div
            className={`mb-6 p-3.5 rounded-xl border text-xs flex items-start gap-2.5 animate-in fade-in ${
              loginMeta?.locked
                ? 'bg-red-50 border-red-300 text-red-800'
                : isInCooldown
                  ? 'bg-amber-50 border-amber-300 text-amber-800'
                  : 'bg-rose-50 border-rose-200 text-rose-700'
            }`}
          >
            {loginMeta?.locked ? (
              <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-red-600" />
            ) : isInCooldown ? (
              <Clock className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
            ) : (
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            )}
            <div className="flex-1 space-y-1">
              <p className="leading-snug font-medium">{error}</p>
              {isSameBlockedEmail && remainingSeconds > 0 && (
                <p className="text-[11px] font-semibold">
                  {loginMeta?.locked
                    ? `Pembekuan berakhir dalam: ${formatCountdown(remainingSeconds)}`
                    : `Coba kembali dalam: ${formatCountdown(remainingSeconds)}`}
                </p>
              )}
            </div>
          </div>
        )}

        {/* Login Form */}
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
          {/* Email Field */}
          <div>
            <label className="form-label" htmlFor="email-input">
              EMAIL
            </label>
            <input
              id="email-input"
              type="email"
              autoComplete="email"
              placeholder="Ketik Email"
              className={`form-input ${errors.email ? 'border-rose-400 focus:ring-rose-200 focus:border-rose-500' : ''}`}
              {...register('email')}
            />
            {errors.email && (
              <p className="text-[11px] text-rose-600 mt-1 font-medium">{errors.email.message}</p>
            )}
          </div>

          {/* Password Field */}
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="form-label mb-0" htmlFor="password-input">
                PASSWORD
              </label>
              <button
                type="button"
                onClick={() => setForgotModalOpen(true)}
                className="text-xs text-primary hover:underline font-medium"
              >
                Lupa Kata Sandi?
              </button>
            </div>
            <div className="relative">
              <input
                id="password-input"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="••••••••"
                className={`form-input pr-11 ${errors.password ? 'border-rose-400 focus:ring-rose-200 focus:border-rose-500' : ''}`}
                {...register('password')}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? 'Sembunyikan password' : 'Lihat password'}
                className="absolute right-1.5 top-1/2 -translate-y-1/2 w-9 h-9 flex items-center justify-center rounded-md text-gray-500 hover:text-gray-700 hover:bg-gray-100/70 transition-colors"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
            {errors.password && (
              <p className="text-[11px] text-rose-600 mt-1 font-medium">{errors.password.message}</p>
            )}
          </div>

          {/* Submit Button */}
          <Button
            type="submit"
            variant="primary"
            size="lg"
            fullWidth
            loading={isLoggingIn}
            disabled={isLoginTemporarilyBlocked}
            rightIcon={ArrowRight}
            className="py-3 mt-2 text-sm font-semibold rounded-xl bg-primary hover:bg-primary-600 shadow-md shadow-primary/20 disabled:opacity-60"
          >
            {isAccountLocked
              ? `Akun Dibekukan (${formatCountdown(remainingSeconds)})`
              : isInCooldown
                ? `Tunggu ${formatCountdown(remainingSeconds)}`
                : 'LOGIN'}
          </Button>
        </form>

        {/* Back Link */}
        <div className="mt-6 text-center">
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-xs text-gray-500 hover:text-gray-800 transition-colors"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Kembali ke Beranda</span>
          </Link>
        </div>
      </div>

      {/* Forgot Password Modal */}
      <Modal
        isOpen={forgotModalOpen}
        onClose={() => setForgotModalOpen(false)}
        title="Pemulihan Kata Sandi"
        description="Masukkan email dinas Anda untuk menerima instruksi reset kata sandi."
      >
        <form onSubmit={handleForgotPassword} className="space-y-4">
          <div>
            <label className="form-label" htmlFor="forgot-email">
              Email Terdaftar
            </label>
            <input
              id="forgot-email"
              type="email"
              value={forgotEmail}
              onChange={(e) => setForgotEmail(e.target.value)}
              placeholder="nama@dumai.go.id"
              required
              className="form-input"
            />
          </div>

          {forgotSuccess && (
            <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-lg">
              Tautan pemulihan kata sandi telah dikirim ke email Anda!
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" size="sm" onClick={() => setForgotModalOpen(false)}>
              Batal
            </Button>
            <Button type="submit" variant="primary" size="sm">
              Kirim Tautan
            </Button>
          </div>
        </form>
      </Modal>

      {/* Footer info */}
      <p className="mt-8 text-xs text-gray-600 text-center relative z-10">
        © 2025 Dinas Komunikasi, Informatika, Statistik dan Persandian Kota Dumai
      </p>
    </main>
  )
}
