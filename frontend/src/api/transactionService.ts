import api from './apiService';
import type { Transaction, CreateTransactionData } from '../types/transaction.types';
export default {
  createTransaction: async(data:CreateTransactionData):Promise<Transaction> => (await api.post('/api/transactions',data)).data,
  confirmTransaction: async(id:number):Promise<Transaction> => (await api.patch(`/api/transactions/${id}/confirm`)).data,
  cancelTransaction: async(id:number):Promise<Transaction> => (await api.patch(`/api/transactions/${id}/cancel`)).data,
  getMyTransactions: async(skip=0):Promise<Transaction[]> => (await api.get('/api/transactions/my',{params:{skip,limit:20}})).data,
};
