import { BarChart3, type LucideIcon, UserRoundCheck, Users } from "lucide-react";

export type RoleKey = "hr" | "manager" | "employee";

interface RoleEntry {
  name: string;
  visit: string;
  about: string;
  icon: LucideIcon;
  /** The sample accounts that open this dashboard. */
  samples: string[];
}

export const roles: Record<RoleKey, RoleEntry> = {
  hr: {
    name: "HR",
    visit: "Visit HR Dashboard",
    about: "Add new joiners and see what is stuck across the company.",
    icon: BarChart3,
    samples: ["hr"],
  },
  manager: {
    name: "Hiring Manager",
    visit: "Visit Hiring Manager Dashboard",
    about: "See who on your team needs help, and offer it.",
    icon: Users,
    samples: ["manager"],
  },
  employee: {
    name: "Employee",
    visit: "Visit Employee Dashboard",
    about: "Follow your 90-day plan, or help someone as a buddy.",
    icon: UserRoundCheck,
    samples: ["joiner", "buddy"],
  },
};

export const roleKeys = Object.keys(roles) as RoleKey[];
export const signInPath = (role: RoleKey) => `/sign-in/${role}`;
