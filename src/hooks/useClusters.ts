/**
 * useClusters - Custom hook for clusters management
 */
import { useState, useCallback } from "react";
import * as api from "../lib/api";

export type Cluster = {
  id: string;
  name: string;
  color?: string;
  description?: string;
  highlightCount?: number;
};

export const useClusters = () => {
  const [clusters, setClusters] = useState<Cluster[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchClusters = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.fetchClusters();
      setClusters(data.clusters || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error loading clusters");
      setClusters([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const createCluster = useCallback(async (name?: string) => {
    try {
      const newCluster = await api.createCluster(name);
      setClusters(prev => [...prev, newCluster]);
      return newCluster;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error creating cluster");
      throw err;
    }
  }, []);

  const updateCluster = useCallback(async (
    clusterId: string,
    data: { name?: string; color?: string; description?: string }
  ) => {
    try {
      const updated = await api.updateCluster(clusterId, data);
      setClusters(prev => prev.map(c => c.id === clusterId ? { ...c, ...updated } : c));
      return updated;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error updating cluster");
      throw err;
    }
  }, []);

  return {
    clusters,
    loading,
    error,
    fetchClusters,
    createCluster,
    updateCluster,
    setClusters
  };
};
