"use client"

import * as React from "react"
import {
  Add01Icon,
  Cancel01Icon,
  CheckmarkCircle01Icon,
  Delete02Icon,
  Settings05Icon,
} from "@hugeicons/core-free-icons"
import { HugeiconsIcon } from "@hugeicons/react"
import { toast } from "sonner"

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerDescription,
  DrawerFooter,
  DrawerHeader,
  DrawerTitle,
} from "@/components/ui/drawer"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useIsMobile } from "@/hooks/use-mobile"

type UserRow = {
  id: string
  name: string | null
  email: string
  isSeedAdmin: boolean
  lastLoginAt: string | null
  createdAt: string
  updatedAt: string
}

function generatePassword(length = 14) {
  const alphabet =
    "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%^&*"
  const randomBytes = new Uint32Array(length)
  crypto.getRandomValues(randomBytes)
  return Array.from(randomBytes, (value) => alphabet[value % alphabet.length]).join("")
}

type UsersManagementProps = {
  initialUsers: UserRow[]
  currentUserId: string
}

export function UsersManagement({
  initialUsers,
  currentUserId,
}: UsersManagementProps) {
  const isMobile = useIsMobile()
  const [users, setUsers] = React.useState<UserRow[]>(initialUsers)
  const [error, setError] = React.useState<string | null>(null)
  const [isDialogOpen, setIsDialogOpen] = React.useState(false)
  const [isEditorOpen, setIsEditorOpen] = React.useState(false)
  const [isDeleteDialogOpen, setIsDeleteDialogOpen] = React.useState(false)
  const [isSubmitting, setIsSubmitting] = React.useState(false)
  const [isUpdating, setIsUpdating] = React.useState(false)
  const [deletingId, setDeletingId] = React.useState<string | null>(null)
  const [activeUser, setActiveUser] = React.useState<UserRow | null>(null)
  const [form, setForm] = React.useState({
    name: "",
    email: "",
    password: "",
  })
  const [editForm, setEditForm] = React.useState({
    name: "",
    email: "",
    password: "",
  })

  function resetForm() {
    setForm({
      name: "",
      email: "",
      password: "",
    })
  }

  function openUserEditor(user: UserRow) {
    setActiveUser(user)
    setEditForm({
      name: user.name ?? "",
      email: user.email,
      password: "",
    })
    setIsEditorOpen(true)
  }

  async function handleCreateUser(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsSubmitting(true)
    setError(null)

    try {
      const response = await fetch("/api/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: form.name.trim(),
          email: form.email.trim(),
          password: form.password,
        }),
      })

      const payload = (await response.json()) as
        | { user: UserRow }
        | { message?: string }

      if (!response.ok) {
        const message =
          "message" in payload
            ? payload.message
            : "Не удалось создать пользователя."
        throw new Error(message ?? "Не удалось создать пользователя.")
      }

      if ("user" in payload) {
        setUsers((prev) => [payload.user, ...prev])
      }

      setIsDialogOpen(false)
      resetForm()
    } catch (createError) {
      setError(
        createError instanceof Error
          ? createError.message
          : "Не удалось создать пользователя."
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleUpdateUser(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (!activeUser) {
      return
    }

    setIsUpdating(true)
    setError(null)

    try {
      const response = await fetch(`/api/users/${activeUser.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: editForm.name.trim(),
          email: editForm.email.trim(),
          password: editForm.password.trim() ? editForm.password : undefined,
        }),
      })

      const payload = (await response.json()) as
        | { user: UserRow }
        | { message?: string }

      if (!response.ok) {
        const message =
          "message" in payload
            ? payload.message
            : "Не удалось обновить пользователя."
        throw new Error(message ?? "Не удалось обновить пользователя.")
      }

      if ("user" in payload) {
        setUsers((prev) =>
          prev.map((user) => (user.id === payload.user.id ? payload.user : user))
        )
      }

      toast.success("Пользователь успешно сохранен.")
      setIsEditorOpen(false)
      setActiveUser(null)
    } catch (updateError) {
      setError(
        updateError instanceof Error
          ? updateError.message
          : "Не удалось обновить пользователя."
      )
    } finally {
      setIsUpdating(false)
    }
  }

  async function handleDeleteUser(id: string) {
    setIsDeleteDialogOpen(false)
    setDeletingId(id)
    setError(null)

    try {
      const response = await fetch(`/api/users/${id}`, {
        method: "DELETE",
      })
      const payload = (await response.json()) as { message?: string }

      if (!response.ok) {
        throw new Error(payload.message ?? "Не удалось удалить пользователя.")
      }

      setUsers((prev) => prev.filter((user) => user.id !== id))
      if (activeUser?.id === id) {
        setIsEditorOpen(false)
        setActiveUser(null)
      }
      toast.success("Пользователь удален.")
    } catch (deleteError) {
      setError(
        deleteError instanceof Error
          ? deleteError.message
          : "Не удалось удалить пользователя."
      )
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="px-4 pb-6 lg:px-6">
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <CardTitle>Пользователи</CardTitle>
            <CardDescription>Всего пользователей: {users.length}</CardDescription>
          </div>

          <Dialog
            open={isDialogOpen}
            onOpenChange={(open) => {
              setIsDialogOpen(open)
              if (!open) {
                resetForm()
              }
            }}
          >
            <DialogTrigger asChild>
              <Button className="w-full sm:w-auto">
                <HugeiconsIcon icon={Add01Icon} strokeWidth={2} />
                Создать пользователя
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Новый пользователь</DialogTitle>
                <DialogDescription>
                  Создайте пользователя для доступа в систему Admin Panel.
                </DialogDescription>
              </DialogHeader>

              <form className="grid gap-4" onSubmit={handleCreateUser}>
                <div className="grid gap-2">
                  <Label htmlFor="user-name">Имя</Label>
                  <Input
                    id="user-name"
                    required
                    minLength={2}
                    value={form.name}
                    onChange={(event) =>
                      setForm((prev) => ({ ...prev, name: event.target.value }))
                    }
                  />
                </div>

                <div className="grid gap-2">
                  <Label htmlFor="user-email">Email</Label>
                  <Input
                    id="user-email"
                    type="email"
                    required
                    value={form.email}
                    onChange={(event) =>
                      setForm((prev) => ({ ...prev, email: event.target.value }))
                    }
                  />
                </div>

                <div className="grid gap-2">
                  <Label htmlFor="user-password">Пароль</Label>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <Input
                      id="user-password"
                      type="text"
                      required
                      minLength={8}
                      value={form.password}
                      onChange={(event) =>
                        setForm((prev) => ({
                          ...prev,
                          password: event.target.value,
                        }))
                      }
                    />
                    <Button
                      type="button"
                      variant="outline"
                      className="w-full sm:w-auto"
                      onClick={() =>
                        setForm((prev) => ({
                          ...prev,
                          password: generatePassword(),
                        }))
                      }
                    >
                      <HugeiconsIcon icon={Settings05Icon} strokeWidth={2} />
                      Генерировать
                    </Button>
                  </div>
                </div>

                <DialogFooter>
                  <Button type="submit" disabled={isSubmitting} className="w-full">
                    <HugeiconsIcon icon={Add01Icon} strokeWidth={2} />
                    {isSubmitting ? "Создаём..." : "Создать"}
                  </Button>
                </DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </CardHeader>

        <CardContent className="space-y-4">
          {error ? (
            <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {error}
            </div>
          ) : null}

          {isMobile ? (
            <div className="grid gap-3">
              {users.length === 0 ? (
                <div className="rounded-lg border p-6 text-center text-sm text-muted-foreground">
                  Пользователей пока нет.
                </div>
              ) : (
                users.map((user) => {
                  const isCurrentUser = user.id === currentUserId
                  return (
                    <button
                      key={user.id}
                      type="button"
                      className="w-full rounded-lg border bg-card p-4 text-left transition-colors hover:bg-accent/30"
                      onClick={() => openUserEditor(user)}
                    >
                      <div className="mb-1 flex items-start justify-between gap-2">
                        <p className="font-medium">{user.name ?? "Без имени"}</p>
                        <Badge variant={isCurrentUser ? "default" : "outline"}>
                          {isCurrentUser ? "Вы" : "Пользователь"}
                        </Badge>
                      </div>
                      <p className="text-sm text-muted-foreground">{user.email}</p>
                      <p className="mt-2 text-xs text-muted-foreground">
                        Последний вход:{" "}
                        {user.lastLoginAt
                          ? new Date(user.lastLoginAt).toLocaleString("ru-RU")
                          : "Еще не входил"}
                      </p>
                    </button>
                  )
                })
              )}
            </div>
          ) : (
            <div className="overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Имя</TableHead>
                    <TableHead>Email</TableHead>
                    <TableHead>Последний вход</TableHead>
                    <TableHead className="w-[240px]">Текущий пользователь</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {users.length === 0 ? (
                    <TableRow>
                      <TableCell
                        colSpan={4}
                        className="py-6 text-center text-muted-foreground"
                      >
                        Пользователей пока нет.
                      </TableCell>
                    </TableRow>
                  ) : (
                    users.map((user) => {
                      const isCurrentUser = user.id === currentUserId
                      return (
                        <TableRow
                          key={user.id}
                          className="cursor-pointer"
                          onClick={() => openUserEditor(user)}
                        >
                          <TableCell className="font-medium">
                            {user.name ?? "Без имени"}
                          </TableCell>
                          <TableCell>{user.email}</TableCell>
                          <TableCell className="text-muted-foreground">
                            {user.lastLoginAt
                              ? new Date(user.lastLoginAt).toLocaleString("ru-RU")
                              : "Еще не входил"}
                          </TableCell>
                          <TableCell>
                            <Badge variant={isCurrentUser ? "default" : "outline"}>
                              {isCurrentUser ? "Да" : "Нет"}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      )
                    })
                  )}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Drawer
        open={isEditorOpen}
        direction={isMobile ? "bottom" : "right"}
        onOpenChange={(open) => {
          setIsEditorOpen(open)
          if (!open) {
            setActiveUser(null)
          }
        }}
      >
        <DrawerContent className="data-[vaul-drawer-direction=right]:w-[40vw] data-[vaul-drawer-direction=right]:max-w-none data-[vaul-drawer-direction=right]:sm:max-w-none">
          <DrawerHeader>
            <div className="flex items-start justify-between gap-3">
              <div>
                <DrawerTitle>Настройки пользователя</DrawerTitle>
                <DrawerDescription>
                  Измените данные пользователя или удалите его.
                </DrawerDescription>
              </div>
              {activeUser ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="text-destructive hover:text-destructive"
                  disabled={
                    deletingId === activeUser.id ||
                    activeUser.id === currentUserId ||
                    activeUser.isSeedAdmin
                  }
                  onClick={() => setIsDeleteDialogOpen(true)}
                >
                  <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} />
                  <span className="sr-only">Удалить пользователя</span>
                </Button>
              ) : null}
            </div>
          </DrawerHeader>

          {activeUser ? (
            <>
              <form
                id="user-settings-form"
                className="grid gap-4 overflow-y-auto px-4"
                onSubmit={handleUpdateUser}
              >
              <div className="grid gap-2">
                <Label htmlFor="edit-user-name">Имя</Label>
                <Input
                  id="edit-user-name"
                  required
                  minLength={2}
                  value={editForm.name}
                  onChange={(event) =>
                    setEditForm((prev) => ({ ...prev, name: event.target.value }))
                  }
                />
              </div>

              <div className="grid gap-2">
                <Label htmlFor="edit-user-email">Email</Label>
                <Input
                  id="edit-user-email"
                  type="email"
                  required
                  value={editForm.email}
                  onChange={(event) =>
                    setEditForm((prev) => ({ ...prev, email: event.target.value }))
                  }
                />
              </div>

              <div className="grid gap-2">
                <Label htmlFor="edit-user-password">Новый пароль (необязательно)</Label>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <Input
                    id="edit-user-password"
                    type="text"
                    minLength={8}
                    placeholder="Оставьте пустым, чтобы не менять"
                    value={editForm.password}
                    onChange={(event) =>
                      setEditForm((prev) => ({
                        ...prev,
                        password: event.target.value,
                      }))
                    }
                  />
                  <Button
                    type="button"
                    variant="outline"
                    className="w-full sm:w-auto"
                    onClick={() =>
                      setEditForm((prev) => ({
                        ...prev,
                        password: generatePassword(),
                      }))
                    }
                  >
                    <HugeiconsIcon icon={Settings05Icon} strokeWidth={2} />
                    Генерировать
                  </Button>
                </div>
              </div>

              </form>

              <DrawerFooter className="border-t border-border/60 bg-popover/95 px-4">
                <div className="grid w-full grid-cols-2 gap-2">
                  <DrawerClose asChild>
                    <Button type="button" variant="outline" className="w-full">
                      <HugeiconsIcon icon={Cancel01Icon} strokeWidth={2} />
                      Отмена
                    </Button>
                  </DrawerClose>
                  <Button
                    type="submit"
                    form="user-settings-form"
                    disabled={isUpdating}
                    className="w-full"
                  >
                    <HugeiconsIcon icon={CheckmarkCircle01Icon} strokeWidth={2} />
                    {isUpdating ? "Сохраняем..." : "Сохранить"}
                  </Button>
                </div>
              </DrawerFooter>
            </>
          ) : null}
        </DrawerContent>
      </Drawer>

      <AlertDialog open={isDeleteDialogOpen} onOpenChange={setIsDeleteDialogOpen}>
        <AlertDialogContent size="sm">
          <AlertDialogHeader>
            <AlertDialogTitle>Удалить пользователя?</AlertDialogTitle>
            <AlertDialogDescription>
              Это действие необратимо. Пользователь потеряет доступ к системе.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Отмена</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => {
                if (activeUser) {
                  void handleDeleteUser(activeUser.id)
                }
              }}
            >
              <HugeiconsIcon icon={Delete02Icon} strokeWidth={2} />
              Удалить
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
