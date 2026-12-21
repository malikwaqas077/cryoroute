import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createHashRouter, Navigate, RouterProvider } from 'react-router-dom'
import { Layout } from './components/Layout'
import './index.css'
import { PlanProvider } from './lib/planStore'
import { Method } from './pages/Method'
import { Overview } from './pages/Overview'
import { PlanPage } from './pages/PlanPage'
import { Tanks } from './pages/Tanks'
import { Twin } from './pages/Twin'

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000, refetchOnWindowFocus: false, retry: 1 } } })

const router = createHashRouter([
  {
    element: <Layout />,
    children: [
      { path: '/', element: <Overview /> },
      { path: '/tanks', element: <Tanks /> },
      { path: '/tanks/:id', element: <Tanks /> },
      { path: '/plan', element: <PlanPage /> },
      { path: '/twin', element: <Twin /> },
      { path: '/method', element: <Method /> },
      { path: '*', element: <Navigate to="/" /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <PlanProvider>
        <RouterProvider router={router} />
      </PlanProvider>
    </QueryClientProvider>
  </StrictMode>,
)
