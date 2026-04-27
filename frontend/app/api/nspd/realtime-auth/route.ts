import { NextResponse } from "next/server"

import {
  buildNspdApiUrl,
  buildNspdRealtimeMetadata,
  getNspdServiceApiKey,
} from "@/lib/nspd-client"

export const runtime = "nodejs"

type RealtimeAuthResponse = {
  token: string
}

export async function GET() {
  try {
    const response = await fetch(buildNspdApiUrl("/tasks/realtime-auth"), {
      headers: {
        "x-api-key": getNspdServiceApiKey(),
      },
      cache: "no-store",
    })

    if (!response.ok) {
      const payload = await response.text()
      return NextResponse.json(
        { message: "Failed to issue realtime token", details: payload || response.statusText },
        { status: response.status }
      )
    }

    const data = (await response.json()) as RealtimeAuthResponse
    if (!data?.token) {
      return NextResponse.json({ message: "Realtime token is missing in response" }, { status: 502 })
    }

    return NextResponse.json(buildNspdRealtimeMetadata(data.token))
  } catch (error) {
    const message = error instanceof Error ? error.message : "Realtime auth failed"
    return NextResponse.json({ message }, { status: 502 })
  }
}
