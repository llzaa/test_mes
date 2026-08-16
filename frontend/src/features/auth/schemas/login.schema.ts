import { z } from 'zod'

// Zod 4 top-level z.email() helper — works with 4.3.6
export const loginSchema = z.object({
  email: z.email('Невалідний email'),
  password: z.string().min(1, 'Пароль обовʼязковий'),
})

type LoginInput = z.infer<typeof loginSchema>
