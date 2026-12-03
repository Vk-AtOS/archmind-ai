"use client";

// Which roles may do what. This mirrors CAN in apps/api/archmind/security.py, which is the rule the
// API enforces (tests/test_web_roles.py fails if the two differ). The web app only uses it to leave out
// controls the signed-in role cannot use; the API still refuses them. Every role can read.
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Me } from "@/lib/types";

export const CAN = {
  manage_users: ["admin"],
  manage_rates: ["admin"],
  view_pilot: ["admin"],
  create_project: ["admin", "project_manager"],
  create_brief: ["admin", "project_manager", "contributor"],
  rate_layout: ["admin", "project_manager", "reviewer"],
  design_interior: ["admin", "project_manager", "contributor"],
} as const satisfies Record<string, readonly string[]>;

export type Permission = keyof typeof CAN;

/** The one "can this role do X" test. An unknown role can do nothing. */
export const can = (role: string | undefined, permission: Permission): boolean =>
  role !== undefined && (CAN[permission] as readonly string[]).includes(role);

let meRequest: Promise<Me> | null = null;

/** The signed-in user, fetched once per page load and shared by every component on the page. */
export function useMe(): Me | null {
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    meRequest ??= api<Me>("/me");
    meRequest.then(setMe, () => {
      meRequest = null; // try again on the next mount; a 401 has already sent the user to sign in
    });
  }, []);
  return me;
}

/** true / false once the role is known, null while loading: controls stay out of the page until then. */
export function useCan(permission: Permission): boolean | null {
  const me = useMe();
  return me ? can(me.role, permission) : null;
}
