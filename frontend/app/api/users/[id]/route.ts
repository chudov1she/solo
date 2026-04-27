import { getServerSession } from "next-auth"
import { NextResponse } from "next/server"
import { hash } from "bcryptjs"
import { z } from "zod"

import { authOptions } from "@/lib/auth-options"
import { prisma } from "@/lib/prisma"

const updateUserSchema = z.object({
  name: z.string().trim().min(2).max(80),
  email: z.string().trim().email(),
  password: z.string().min(8).max(128).optional(),
})

function unauthorizedResponse() {
  return NextResponse.json({ message: "Unauthorized" }, { status: 401 })
}

function forbiddenResponse() {
  return NextResponse.json({ message: "Forbidden" }, { status: 403 })
}

export async function PATCH(
  request: Request,
  context: { params: Promise<{ id: string }> }
) {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    return unauthorizedResponse()
  }

  if (session.user.role !== "ADMIN") {
    return forbiddenResponse()
  }

  const { id } = await context.params

  const payload = await request.json()
  const parsed = updateUserSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { message: "Validation failed", issues: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const existingUser = await prisma.user.findUnique({
    where: { id },
    select: { id: true, email: true, isSeedAdmin: true },
  })

  if (!existingUser) {
    return NextResponse.json({ message: "Пользователь не найден." }, { status: 404 })
  }

  const nextEmail = parsed.data.email.toLowerCase()
  if (nextEmail !== existingUser.email) {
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
    where: { id },
    data: {
      name: parsed.data.name,
      email: nextEmail,
      ...(passwordHash ? { passwordHash } : {}),
    },
    select: {
      id: true,
      name: true,
      email: true,
      isSeedAdmin: true,
      lastLoginAt: true,
      createdAt: true,
      updatedAt: true,
    },
  })

  return NextResponse.json({ user })
}

export async function DELETE(
  _request: Request,
  context: { params: Promise<{ id: string }> }
) {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    return unauthorizedResponse()
  }

  if (session.user.role !== "ADMIN") {
    return forbiddenResponse()
  }

  const { id } = await context.params

  if (id === session.user.id) {
    return NextResponse.json(
      { message: "Нельзя удалить текущего авторизованного пользователя." },
      { status: 400 }
    )
  }

  const existingUser = await prisma.user.findUnique({
    where: { id },
    select: { id: true, isSeedAdmin: true },
  })

  if (!existingUser) {
    return NextResponse.json({ message: "Пользователь не найден." }, { status: 404 })
  }

  if (existingUser.isSeedAdmin) {
    return NextResponse.json(
      { message: "Нельзя удалить главного seed-админа." },
      { status: 400 }
    )
  }

  await prisma.user.delete({ where: { id } })

  return NextResponse.json({ success: true })
}
