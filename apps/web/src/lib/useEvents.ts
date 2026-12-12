"use client";
// Live job and status events from `GET /api/events` (SSE, 00 §7). EventSource reconnects by itself.
import { useEffect, useRef, useState } from "react";

export interface ServerEvent {
  type: string;
  [key: string]: unknown;
}

export interface EventsFilter {
  concertId?: string;
  fanToken?: string;
}

export function useEvents(filter: EventsFilter, onEvent?: (event: ServerEvent) => void) {
  const [connected, setConnected] = useState(false);
  const [last, setLast] = useState<ServerEvent | null>(null);
  const handler = useRef(onEvent);
  handler.current = onEvent;

  useEffect(() => {
    const params = new URLSearchParams();
    if (filter.concertId) params.set("concert_id", filter.concertId);
    if (filter.fanToken) params.set("fan_token", filter.fanToken);
    const source = new EventSource(`/api/events${params.size ? `?${params}` : ""}`, { withCredentials: true });
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    source.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data) as ServerEvent;
        setLast(event);
        handler.current?.(event);
      } catch {
        // comments and keep-alives are not JSON
      }
    };
    return () => source.close();
  }, [filter.concertId, filter.fanToken]);

  return { connected, last };
}
