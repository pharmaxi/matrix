import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@/test/utils'
import DataSourceProgress, { type DataSourceStatus } from '@/components/DataSourceProgress'

describe('Results Display Tests (Task 4.5)', () => {
  describe('SubTask 4.5.1: FDA data display', () => {
    it('should display FDA data source in progress', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'running' },
        { id: 'fda_guid', name: 'FDA PSG', status: 'pending' },
        { id: 'ema', name: 'EMA', status: 'pending' },
        { id: 'pmda', name: 'PMDA', status: 'pending' },
        { id: 'pubmed', name: 'PubMed', status: 'pending' },
        { id: 'ich_m13a', name: 'ICH M13A', status: 'pending' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('FDA (openFDA)')).toBeInTheDocument()
      expect(screen.getByText('查询中')).toBeInTheDocument()
    })

    it('should display FDA success status', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'success' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('FDA (openFDA)')).toBeInTheDocument()
      expect(screen.getByText('✓ 成功')).toBeInTheDocument()
    })
  })

  describe('SubTask 4.5.2: EMA data display', () => {
    it('should display EMA data source in progress', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'ema', name: 'EMA', status: 'running' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('EMA')).toBeInTheDocument()
      expect(screen.getByText('查询中')).toBeInTheDocument()
    })

    it('should display EMA success status', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'ema', name: 'EMA', status: 'success' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('EMA')).toBeInTheDocument()
      expect(screen.getByText('✓ 成功')).toBeInTheDocument()
    })
  })

  describe('SubTask 4.5.3: PubMed data display', () => {
    it('should display PubMed data source in progress', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'pubmed', name: 'PubMed', status: 'running' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('PubMed')).toBeInTheDocument()
      expect(screen.getByText('查询中')).toBeInTheDocument()
    })

    it('should display PubMed success status', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'pubmed', name: 'PubMed', status: 'success' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('PubMed')).toBeInTheDocument()
      expect(screen.getByText('✓ 成功')).toBeInTheDocument()
    })
  })

  describe('SubTask 4.5.4: ICH M13A data display', () => {
    it('should display ICH M13A data source in progress', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'ich_m13a', name: 'ICH M13A', status: 'running' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('ICH M13A')).toBeInTheDocument()
      expect(screen.getByText('查询中')).toBeInTheDocument()
    })

    it('should display ICH M13A success status', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'ich_m13a', name: 'ICH M13A', status: 'success' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('ICH M13A')).toBeInTheDocument()
      expect(screen.getByText('✓ 成功')).toBeInTheDocument()
    })
  })

  describe('Progress display', () => {
    it('should display progress percentage', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'success' },
        { id: 'ema', name: 'EMA', status: 'success' },
        { id: 'pubmed', name: 'PubMed', status: 'pending' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText(/2 \/ 3 数据源已完成/)).toBeInTheDocument()
      expect(screen.getByText('67%')).toBeInTheDocument()
    })

    it('should display elapsed time when startTime is provided', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'running' },
      ]
      
      render(<DataSourceProgress sources={sources} startTime={Date.now() - 30000} />)
      
      expect(screen.getByText(/已用/)).toBeInTheDocument()
      expect(screen.getByText(/预估剩余/)).toBeInTheDocument()
    })

    it('should display error status correctly', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'error', message: 'Connection failed' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('✗ 失败')).toBeInTheDocument()
    })

    it('should display not_found status correctly', async () => {
      const sources: DataSourceStatus[] = [
        { id: 'fda', name: 'FDA (openFDA)', status: 'not_found' },
      ]
      
      render(<DataSourceProgress sources={sources} />)
      
      expect(screen.getByText('无数据')).toBeInTheDocument()
    })
  })
})
