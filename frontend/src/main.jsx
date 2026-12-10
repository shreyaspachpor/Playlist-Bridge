import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { LazyMotion, MotionConfig } from 'motion/react'
import App from './App.jsx'
import './index.css'

const loadMotionFeatures = () => import('./motionFeatures.js').then((mod) => mod.default)

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: false,
    },
  },
})

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      {/* LazyMotion + `m` components keep motion's bundle small; reducedMotion honours the OS setting. */}
      <LazyMotion features={loadMotionFeatures} strict>
        <MotionConfig reducedMotion="user" transition={{ type: 'spring', stiffness: 380, damping: 34 }}>
          <App />
        </MotionConfig>
      </LazyMotion>
    </QueryClientProvider>
  </React.StrictMode>,
)
