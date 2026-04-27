import { UserRole } from "@prisma/client"
import { hash } from "bcryptjs"
import {
  SEED_ADMIN_EMAIL,
  SEED_ADMIN_NAME,
  SEED_ADMIN_PASSWORD,
} from "../lib/auth-constants"
import { prisma } from "../lib/prisma"

async function main() {
  const adminEmail = process.env.ADMIN_EMAIL ?? SEED_ADMIN_EMAIL
  const adminPassword = process.env.ADMIN_PASSWORD ?? SEED_ADMIN_PASSWORD
  const adminName = process.env.ADMIN_NAME ?? SEED_ADMIN_NAME

  const passwordHash = await hash(adminPassword, 12)

  await prisma.user.upsert({
    where: { email: adminEmail },
    update: {
      name: adminName,
      passwordHash,
      role: UserRole.ADMIN,
      isSeedAdmin: true,
    },
    create: {
      email: adminEmail,
      name: adminName,
      passwordHash,
      role: UserRole.ADMIN,
      isSeedAdmin: true,
    },
  })
}

main()
  .then(async () => {
    await prisma.$disconnect()
  })
  .catch(async (error) => {
    console.error(error)
    await prisma.$disconnect()
    process.exit(1)
  })
