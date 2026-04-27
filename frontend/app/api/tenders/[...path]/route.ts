import { NextRequest, NextResponse } from "next/server"

import { proxyTendersRequest } from "@/lib/tenders-client"

export const runtime = "nodejs"

async function handle(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  try {
    const { path } = await context.params
    if (!path || path.length === 0) {
      return NextResponse.json({ message: "Tenders route path is required" }, { status: 400 })
    }
    const downstreamPath = `/${path.join("/")}`
    return await proxyTendersRequest(request, downstreamPath)
  } catch (error) {
    const message = error instanceof Error ? error.message : "Tenders proxy request failed"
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
