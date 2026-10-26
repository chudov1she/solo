import { NextRequest, NextResponse } from "next/server"

import { proxyRealtyRequest } from "@/lib/realty-client"

export const runtime = "nodejs"

async function handle(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  try {
    const { path } = await context.params
    if (!path || path.length === 0) {
      return NextResponse.json({ message: "Realty route path is required" }, { status: 400 })
    }
    const downstreamPath = `/${path.join("/")}`
    return await proxyRealtyRequest(request, downstreamPath)
  } catch (error) {
    const message = error instanceof Error ? error.message : "Realty proxy request failed"
    return NextResponse.json({ message }, { status: 502 })
  }
}

export async function GET(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, context)
}

export async function POST(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, context)
}

export async function PUT(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, context)
}

export async function PATCH(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, context)
}

export async function DELETE(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  return handle(request, context)
}
