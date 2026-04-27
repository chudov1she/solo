import { NextResponse } from "next/server"

import { buildTendersApiUrl, getTendersServiceApiKey } from "@/lib/tenders-client"

export const runtime = "nodejs"
export const dynamic = "force-dynamic"

export async function GET() {
  try {
    const url = buildTendersApiUrl("/realtime/parse-state")
    const upstream = await fetch(url, {
      headers: { "x-api-key": getTendersServiceApiKey() },
      cache: "no-store",
    })
    const text = await upstream.text()
    return new NextResponse(text, {
      status: upstream.status,
      headers: {
        "content-type": upstream.headers.get("content-type") ?? "application/json",
      },
    })
  } catch (e) {
    const message = e instanceof Error ? e.message : "Tenders realtime proxy failed"
    return NextResponse.json({ message }, { status: 502 })
  }
}
