import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import App from './App.jsx'

afterEach(cleanup)

test('tells the user to stay on dry ground', () => {
  render(<App />)
  expect(screen.getByRole('heading', { name: 'DryDay' })).toBeTruthy()
  expect(screen.getByText(/stay on dry ground/i)).toBeTruthy()
})
