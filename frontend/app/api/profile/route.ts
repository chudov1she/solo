import { hash } from "bcryptjs"
import { getServerSession } from "next-auth"
import { NextResponse } from "next/server"
import { z } from "zod"

import { authOptions } from "@/lib/auth-options"
import { prisma } from "@/lib/prisma"

const updateProfileSchema = z.object({
  name: z.string().trim().min(2).max(80),
  email: z.string().trim().email(),
  password: z.string().min(8).max(128).optional(),
})

export async function PATCH(request: Request) {
  const session = await getServerSession(authOptions)

  if (!session?.user?.id) {
    return NextResponse.json({ message: "Unauthorized" }, { status: 401 })
  }

  const payload = await request.json()
  const parsed = updateProfileSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { message: "Validation failed", issues: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const currentUser = await prisma.user.findUnique({
    where: { id: session.user.id },
    select: { id: true, email: true },
  })

  if (!currentUser) {
    return NextResponse.json({ message: "Пользователь не найден." }, { status: 404 })
  }

  const nextEmail = parsed.data.email.toLowerCase()
  if (nextEmail !== currentUser.email) {
    const duplicate = await prisma.user.findUnique({
      where: { email: nextEmail },
      select: { id: true },
    })

    if (duplicate) {
      return NextResponse.json(
        { message: "Пользователь с таким email уже существует." },
        { status: 409 }
      )
    }
  }

  const passwordHash = parsed.data.password
    ? await hash(parsed.data.password, 12)
    : undefined

  const user = await prisma.user.update({
    where: { id: currentUser.id },
    data: {
      name: parsed.data.name,
      email: nextEmail,
      ...(passwordHash ? { passwordHash } : {}),
    },
    select: {
      id: true,
      name: true,
      email: true,
    },
  })

  return NextResponse.json({ user })
}
