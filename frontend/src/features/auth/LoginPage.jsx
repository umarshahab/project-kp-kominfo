import { useState, useEffect } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { zodResolver } from '@hookform/resolvers/zod'
import { Eye, EyeOff, ArrowRight, ArrowLeft, AlertCircle, KeyRound } from 'lucide-react'
import { useAuthStore } from '@/store/useAuthStore'
import { DumaiLogo } from '@/components/layout/DumaiBrand'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { MOCK_USERS } from '@/mocks/mockData'

const loginSchema = z.object({
  email: z.string().min(1, 'Email wajib diisi').email('Format email tidak valid'),
  password: z.string().min(1, 'Kata sandi wajib diisi'),
})

export function LoginPage() {
  const [showPassword, setShowPassword] = useState(false)
  const [forgotModalOpen, setForgotModalOpen] = useState(false)
  const [forgotEmail, setForgotEmail] = useState('')
  const [forgotSuccess, setForgotSuccess] = useState(false)

  const { user, isAuthenticated, login, isLoggingIn, error, clearError } = useAuthStore()
  const navigate = useNavigate()
  const location = useLocation()

  const from = location.state?.from?.pathname || '/'

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate(from, { replace: true })
    }
  }, [isAuthenticated, user, navigate, from])

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: 'admin@dumai.go.id',
      password: 'admin123',
    },
  })

  const onSubmit = async (data) => {
    clearError()
    const result = await login(data.email, data.password)
    if (result.success) {
      navigate(from, { replace: true })
    }
  }

  const handleQuickLogin = (mockUser) => {
    setValue('email', mockUser.email)
    setValue('password', mockUser.password)
    clearError()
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
    <div className="min-h-screen bg-surface-bg flex flex-col justify-center items-center p-4 relative">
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

        {/* Global Error Banner */}
        {error && (
          <div className="mb-6 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-2.5 animate-in fade-in">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span className="leading-snug">{error}</span>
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
                placeholder="••••••••"
                className={`form-input pr-10 ${errors.password ? 'border-rose-400 focus:ring-rose-200 focus:border-rose-500' : ''}`}
                {...register('password')}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                aria-label={showPassword ? 'Sembunyikan password' : 'Lihat password'}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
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
            rightIcon={ArrowRight}
            className="py-3 mt-2 text-sm font-semibold rounded-xl bg-primary hover:bg-primary-600 shadow-md shadow-primary/20"
          >
            LOGIN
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

        {/* Quick Test Credentials Box */}
        <div className="mt-8 pt-5 border-t border-gray-100">
          <p className="text-[10px] uppercase font-bold text-gray-400 tracking-wider text-center mb-2.5 flex items-center justify-center gap-1">
            <KeyRound className="w-3 h-3 text-primary" /> Akun Mock untuk Pengujian
          </p>
          <div className="grid grid-cols-3 gap-2">
            {MOCK_USERS.map((u) => (
              <button
                key={u.role}
                type="button"
                onClick={() => handleQuickLogin(u)}
                className="px-2 py-1.5 rounded-lg border border-gray-200 hover:border-primary/50 hover:bg-blue-50/50 text-[11px] text-gray-700 font-medium transition-all text-center"
              >
                <span className="capitalize block font-semibold text-primary">{u.role}</span>
                <span className="text-[9px] text-gray-400 block truncate">{u.name.split(' ')[0]}</span>
              </button>
            ))}
          </div>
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
      <p className="mt-8 text-xs text-gray-400 text-center relative z-10">
        © 2025 Dinas Komunikasi, Informatika, Statistik dan Persandian Kota Dumai
      </p>
    </div>
  )
}
