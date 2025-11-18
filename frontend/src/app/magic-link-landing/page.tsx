import { Suspense } from 'react'
import MagicLinkContent from '../components/MagicLinkContent'


/**
 * MagicLinkLanding component that serves as the landing page for magic link authentication.
 * It uses React's Suspense to handle loading states and displays the MagicLinkContent component.
 * This component is designed to be used in a Next.js application, specifically for handling magic link authentication flows.
 * It retrieves the magic link parameters from the URL and manages the authentication state.
 */
export default function MagicLinkLanding() {
  return (
    <Suspense fallback={<div>Loading...</div>}>
      <MagicLinkContent />
    </Suspense>
  )
}