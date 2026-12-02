import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'SONIQ AI Studio', description: 'Arabic-first AI audio engineering studio' };
export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ar" dir="rtl"><body>{children}</body></html>;
}
