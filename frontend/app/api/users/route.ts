import { hash } from "bcryptjs"
import { UserRole } from "@prisma/client"
import { getServerSession } from "next-auth"
import { NextResponse } from "next/server"
import { z } from "zod"

import { authOptions } from "@/lib/auth-options"
import { prisma } from "@/lib/prisma"

const createUserSchema = z.object({
  name: z.string().trim().min(2).max(80),
  email: z.string().trim().email(),
  password: z.string().min(8).max(128),
})

function unauthorizedResponse() {
  return NextResponse.json({ message: "Unauthorized" }, { status: 401 })
}

function forbiddenResponse() {
  return NextResponse.json({ message: "Forbidden" }, { status: 403 })
}

export async function GET() {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    return unauthorizedResponse()
  }

  const users = await prisma.user.findMany({
    orderBy: { createdAt: "desc" },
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

  return NextResponse.json({ users })
}

export async function POST(request: Request) {
  const session = await getServerSession(authOptions)

  if (!session?.user) {
    return unauthorizedResponse()
  }

  if (session.user.role !== "ADMIN") {
    return forbiddenResponse()
  }

  const payload = await request.json()
  const parsed = createUserSchema.safeParse(payload)

  if (!parsed.success) {
    return NextResponse.json(
      { message: "Validation failed", issues: parsed.error.flatten() },
      { status: 400 }
    )
  }

  const email = parsed.data.email.toLowerCase()
  const existingUser = await prisma.user.findUnique({
    where: { email },
    select: { id: true },
  })

  if (existingUser) {
    return NextResponse.json(
      { message: "Пользователь с таким email уже существует." },
      { status: 409 }
    )
  }

  const passwordHash = await hash(parsed.data.password, 12)

  const user = await prisma.user.create({
    data: {
      name: parsed.data.name,
      email,
      passwordHash,
      role: UserRole.MANAGER,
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

  return NextResponse.json({ user }, { status: 201 })
}
