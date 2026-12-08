import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@/test/utils'
import ThemeToggle from '@/components/ThemeToggle'
import { ThemeProvider, useTheme } from '@/contexts/ThemeContext'

const TestThemeConsumer = () => {
  const { theme } = useTheme()
  return <div data-testid="current-theme">{theme}</div>
}

describe('Theme Toggle Tests (Task 4.7)', () => {
  beforeEach(() => {
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  afterEach(() => {
    localStorage.clear()
    document.documentElement.classList.remove('dark')
  })

  describe('SubTask 4.7.1: Dark mode toggle', () => {
    it('should toggle from light to dark mode', () => {
      localStorage.setItem('pharmaintel-theme', 'light')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('title', '切换到深色模式')
      
      fireEvent.click(button)
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('dark')
      expect(button).toHaveAttribute('title', '切换到浅色模式')
    })

    it('should add dark class to document root when toggling to dark mode', () => {
      localStorage.setItem('pharmaintel-theme', 'light')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      fireEvent.click(button)
      
      expect(document.documentElement.classList.contains('dark')).toBe(true)
    })

    it('should display moon icon in light mode', () => {
      localStorage.setItem('pharmaintel-theme', 'light')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      const svg = button.querySelector('svg')
      expect(svg).toBeInTheDocument()
      expect(svg).toHaveClass('text-slate-600')
    })
  })

  describe('SubTask 4.7.2: Light mode toggle', () => {
    it('should toggle from dark to light mode', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('title', '切换到浅色模式')
      
      fireEvent.click(button)
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('light')
      expect(button).toHaveAttribute('title', '切换到深色模式')
    })

    it('should remove dark class from document root when toggling to light mode', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      document.documentElement.classList.add('dark')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      fireEvent.click(button)
      
      expect(document.documentElement.classList.contains('dark')).toBe(false)
    })

    it('should display sun icon in dark mode', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      const svg = button.querySelector('svg')
      expect(svg).toBeInTheDocument()
      expect(svg).toHaveClass('text-yellow-400')
    })
  })

  describe('SubTask 4.7.3: Theme persistence', () => {
    it('should persist theme to localStorage when toggled', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      fireEvent.click(button)
      
      expect(localStorage.getItem('pharmaintel-theme')).toBe('light')
    })

    it('should load persisted theme from localStorage on mount', () => {
      localStorage.setItem('pharmaintel-theme', 'light')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('light')
      expect(screen.getByRole('button')).toHaveAttribute('title', '切换到深色模式')
    })

    it('should default to dark theme when no theme is stored', () => {
      render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('dark')
      expect(screen.getByRole('button')).toHaveAttribute('title', '切换到浅色模式')
    })

    it('should persist dark theme to localStorage', () => {
      localStorage.setItem('pharmaintel-theme', 'light')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      fireEvent.click(button)
      
      expect(localStorage.getItem('pharmaintel-theme')).toBe('dark')
    })

    it('should maintain theme across re-renders', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      
      const { rerender } = render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('dark')
      
      rerender(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      expect(screen.getByTestId('current-theme')).toHaveTextContent('dark')
    })
  })

  describe('Additional theme tests', () => {
    it('should have correct button styling', () => {
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      expect(button).toHaveClass('p-2')
      expect(button).toHaveClass('rounded-lg')
    })

    it('should be accessible with title attribute', () => {
      render(
        <ThemeProvider>
          <ThemeToggle />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      expect(button).toHaveAttribute('title')
    })

    it('should toggle multiple times correctly', () => {
      localStorage.setItem('pharmaintel-theme', 'dark')
      
      render(
        <ThemeProvider>
          <ThemeToggle />
          <TestThemeConsumer />
        </ThemeProvider>
      )
      
      const button = screen.getByRole('button')
      
      fireEvent.click(button)
      expect(screen.getByTestId('current-theme')).toHaveTextContent('light')
      
      fireEvent.click(button)
      expect(screen.getByTestId('current-theme')).toHaveTextContent('dark')
      
      fireEvent.click(button)
      expect(screen.getByTestId('current-theme')).toHaveTextContent('light')
    })
  })
})
