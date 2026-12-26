import { redirect } from "next/navigation";
import { Landing } from "@/components/landing/landing";

type SearchParams = Record<string, string | string[] | undefined>;

export default async function Home({ searchParams }: { searchParams: Promise<SearchParams> }) {
  const params = await searchParams;
  if (["view", "run", "workspace"].some((key) => key in params)) {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) {
      if (Array.isArray(value)) value.forEach((item) => query.append(key, item));
      else if (value !== undefined) query.append(key, value);
    }
    redirect(`/workspace?${query.toString()}`);
  }
  return <Landing />;
}
