import { NextRequest, NextResponse } from "next/server";

const LOGIN_COOKIE_KEY = "datcapital_access_token";

const PROTECTED_PATHS = [
  "/dashboard",
  "/screener",
  "/account",
  "/stock",
  "/news",
  "/guide",
];

function isProtectedPath(pathname: string) {
  return PROTECTED_PATHS.some(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (!isProtectedPath(pathname)) {
    return NextResponse.next();
  }

  const token = request.cookies.get(LOGIN_COOKIE_KEY)?.value;

  if (token) {
    return NextResponse.next();
  }

  const homeUrl = new URL("/", request.url);
  homeUrl.searchParams.set("login", "1");
  homeUrl.searchParams.set("next", `${pathname}${search}`);

  return NextResponse.redirect(homeUrl);
}

export const config = {
  matcher: [
    "/dashboard/:path*",
    "/screener/:path*",
    "/account/:path*",
    "/stock/:path*",
    "/news/:path*",
    "/guide/:path*",
  ],
};