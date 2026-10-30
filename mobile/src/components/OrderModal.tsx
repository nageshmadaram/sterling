import React, { useRef, useState } from 'react';
import { 
  Modal, View, Text, StyleSheet, TouchableOpacity, TextInput, 
  TouchableWithoutFeedback, Keyboard, ActivityIndicator, Alert 
} from 'react-native';
import { api } from '../services/api';
import { themeFor, type NativeThemePalette } from '../styles/theme';
import { useTheme } from '../store/useStore';
import { Ionicons } from '@expo/vector-icons';

interface OrderModalProps {
  visible: boolean;
  onClose: () => void;
  symbol: string;
}

export default function OrderModal({ visible, onClose, symbol }: OrderModalProps) {
  const currentTheme = useTheme();
  const palette = React.useMemo(() => themeFor(currentTheme), [currentTheme]);
  const styles = React.useMemo(() => makeStyles(palette), [palette]);
  const [side, setSide] = useState<'BUY' | 'SELL'>('BUY');
  const [orderType, setOrderType] = useState<'MARKET' | 'LIMIT'>('MARKET');
  const [quantity, setQuantity] = useState('10');
  const [price, setPrice] = useState('100.0');
  const [product, setProduct] = useState<'MIS' | 'CNC'>('MIS');
  const [loading, setLoading] = useState(false);

  const submitting = useRef(false);

  const handleSubmit = async () => {
    if (submitting.current) return;
    const qty = Number(quantity);
    const limitPrice = Number(price);

    if (!Number.isSafeInteger(qty) || qty <= 0) {
      Alert.alert('Invalid Quantity', 'Please enter a valid positive integer.');
      return;
    }

    if (orderType === 'LIMIT' && (!Number.isFinite(limitPrice) || limitPrice <= 0)) {
      Alert.alert('Invalid Price', 'Please enter a valid positive price.');
      return;
    }

    submitting.current = true;
    setLoading(true);

    try {
      const payload = {
        tradingsymbol: symbol.split(':').pop() || symbol,
        exchange: symbol.includes(':') ? symbol.split(':')[0] : 'NSE',
        transaction_type: side,
        order_type: orderType,
        quantity: qty,
        price: orderType === 'LIMIT' ? limitPrice : 0,
        product,
        variety: 'regular'
      };
      await api.post('/api/v1/kite/orders', payload);
      Alert.alert('Success', `Kite ${side} order placed successfully.`);
      onClose();
    } catch (e: any) {
      Alert.alert('Order Failed', e.message || 'Unknown error occurred.');
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  };

  const handleAdjustQty = (amt: number) => {
    const currentVal = parseInt(quantity, 10) || 0;
    const nextVal = Math.max(1, currentVal + amt);
    setQuantity(String(nextVal));
  };

  return (
    <Modal
      visible={visible}
      animationType="slide"
      transparent={true}
      onRequestClose={onClose}
    >
      <TouchableWithoutFeedback onPress={() => { Keyboard.dismiss(); onClose(); }}>
        <View style={styles.backdrop}>
          <TouchableWithoutFeedback>
            <View style={styles.sheet}>
              <View style={styles.header}>
                <View>
                  <Text style={styles.title}>Place Order</Text>
                  <Text style={styles.subtitle}>{symbol} • KITE</Text>
                </View>
                <TouchableOpacity onPress={onClose}>
                  <Ionicons name="close" size={24} color={palette.colors.textDim} />
                </TouchableOpacity>
              </View>

              {/* BUY / SELL Switcher */}
              <View style={styles.tabRow}>
                <TouchableOpacity 
                  style={[
                    styles.tabButton, 
                    side === 'BUY' ? { backgroundColor: palette.colors.green } : styles.tabInactive
                  ]}
                  onPress={() => setSide('BUY')}
                >
                  <Text style={[styles.tabText, side === 'BUY' && {color: palette.colors.onAccent}]}>BUY</Text>
                </TouchableOpacity>
                <TouchableOpacity 
                  style={[
                    styles.tabButton, 
                    side === 'SELL' ? { backgroundColor: palette.colors.red } : styles.tabInactive
                  ]}
                  onPress={() => setSide('SELL')}
                >
                  <Text style={[styles.tabText, side === 'SELL' && {color: palette.colors.onAccent}]}>SELL</Text>
                </TouchableOpacity>
              </View>

              {/* Order Type Selector */}
              <View style={styles.labelValueRow}>
                <Text style={styles.sectionLabel}>ORDER TYPE</Text>
                <View style={styles.segmentContainer}>
                  <TouchableOpacity 
                    style={[styles.segment, orderType === 'MARKET' ? styles.segmentActive : null]}
                    onPress={() => setOrderType('MARKET')}
                  >
                    <Text style={[styles.segmentText, orderType === 'MARKET' ? styles.segmentTextActive : null]}>MARKET</Text>
                  </TouchableOpacity>
                  <TouchableOpacity 
                    style={[styles.segment, orderType === 'LIMIT' ? styles.segmentActive : null]}
                    onPress={() => setOrderType('LIMIT')}
                  >
                    <Text style={[styles.segmentText, orderType === 'LIMIT' ? styles.segmentTextActive : null]}>LIMIT</Text>
                  </TouchableOpacity>
                </View>
              </View>

              {/* Product Selector */}
                <View style={styles.labelValueRow}>
                  <Text style={styles.sectionLabel}>PRODUCT TYPE</Text>
                  <View style={styles.segmentContainer}>
                    <TouchableOpacity 
                      style={[styles.segment, product === 'MIS' ? styles.segmentActive : null]}
                      onPress={() => setProduct('MIS')}
                    >
                      <Text style={[styles.segmentText, product === 'MIS' ? styles.segmentTextActive : null]}>INTRADAY (MIS)</Text>
                    </TouchableOpacity>
                    <TouchableOpacity 
                      style={[styles.segment, product === 'CNC' ? styles.segmentActive : null]}
                      onPress={() => setProduct('CNC')}
                    >
                      <Text style={[styles.segmentText, product === 'CNC' ? styles.segmentTextActive : null]}>DELIVERY (CNC)</Text>
                    </TouchableOpacity>
                  </View>
                </View>

              {/* Quantity Selector */}
              <View style={styles.inputContainer}>
                <Text style={styles.inputLabel}>QUANTITY</Text>
                <View style={styles.qtyInputRow}>
                  <TouchableOpacity style={styles.qtyAdjBtn} onPress={() => handleAdjustQty(-10)}>
                    <Text style={styles.qtyAdjText}>-10</Text>
                  </TouchableOpacity>
                  <TouchableOpacity style={styles.qtyAdjBtn} onPress={() => handleAdjustQty(-1)}>
                    <Text style={styles.qtyAdjText}>-1</Text>
                  </TouchableOpacity>
                  
                  <TextInput
                    style={styles.textInput}
                    value={quantity}
                    onChangeText={setQuantity}
                    keyboardType="number-pad"
                    placeholderTextColor={palette.colors.textMuted}
                  />

                  <TouchableOpacity style={styles.qtyAdjBtn} onPress={() => handleAdjustQty(1)}>
                    <Text style={styles.qtyAdjText}>+1</Text>
                  </TouchableOpacity>
                  <TouchableOpacity style={styles.qtyAdjBtn} onPress={() => handleAdjustQty(10)}>
                    <Text style={styles.qtyAdjText}>+10</Text>
                  </TouchableOpacity>
                </View>
              </View>

              {/* Price Selector (LIMIT ONLY) */}
              {orderType === 'LIMIT' && (
                <View style={styles.inputContainer}>
                  <Text style={styles.inputLabel}>PRICE</Text>
                  <TextInput
                    style={styles.textInput}
                    value={price}
                    onChangeText={setPrice}
                    keyboardType="numeric"
                    placeholderTextColor={palette.colors.textMuted}
                  />
                </View>
              )}

              {/* Submit Order Action Button */}
              <TouchableOpacity 
                style={[
                  styles.submitBtn, 
                  { backgroundColor: side === 'BUY' ? palette.colors.green : palette.colors.red }
                ]}
                onPress={handleSubmit}
                disabled={loading}
              >
                {loading ? (
                  <ActivityIndicator color={palette.colors.onAccent} />
                ) : (
                  <Text style={styles.submitBtnText}>
                    PLACE {side} ORDER
                  </Text>
                )}
              </TouchableOpacity>
            </View>
          </TouchableWithoutFeedback>
        </View>
      </TouchableWithoutFeedback>
    </Modal>
  );
}

const makeStyles = (palette: NativeThemePalette) => StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: palette.colors.overlayScrim,
    justifyContent: 'flex-end',
  },
  sheet: {
    backgroundColor: palette.colors.bgCard,
    borderTopLeftRadius: palette.borderRadius.lg,
    borderTopRightRadius: palette.borderRadius.lg,
    padding: palette.spacing.lg,
    borderTopColor: palette.colors.border,
    borderTopWidth: 1,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: palette.spacing.md,
  },
  title: {
    color: palette.colors.textBright,
    fontSize: 18,
    fontWeight: '800',
  },
  subtitle: {
    color: palette.colors.textMuted,
    fontSize: 11,
    fontWeight: '600',
    marginTop: 2,
  },
  tabRow: {
    flexDirection: 'row',
    borderRadius: palette.borderRadius.md,
    overflow: 'hidden',
    marginBottom: palette.spacing.md,
  },
  tabButton: {
    flex: 1,
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  tabInactive: {
    backgroundColor: palette.colors.bgHeader,
  },
  tabText: {
    color: palette.colors.textBright,
    fontWeight: '800',
    fontSize: 14,
    letterSpacing: 0.5,
  },
  labelValueRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: palette.spacing.md,
  },
  sectionLabel: {
    color: palette.colors.textMuted,
    fontSize: 10,
    fontWeight: '700',
  },
  segmentContainer: {
    flexDirection: 'row',
    backgroundColor: palette.colors.bgHeader,
    borderRadius: palette.borderRadius.sm,
    padding: 2,
    borderWidth: 1,
    borderColor: palette.colors.border,
  },
  segment: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: palette.borderRadius.sm,
  },
  segmentActive: {
    backgroundColor: palette.colors.border,
  },
  segmentText: {
    color: palette.colors.textMuted,
    fontSize: 10,
    fontWeight: '700',
  },
  segmentTextActive: {
    color: palette.colors.textBright,
  },
  inputContainer: {
    marginBottom: palette.spacing.md,
  },
  inputLabel: {
    color: palette.colors.textMuted,
    fontSize: 10,
    fontWeight: '700',
    marginBottom: 6,
  },
  qtyInputRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  qtyAdjBtn: {
    backgroundColor: palette.colors.bgHeader,
    borderColor: palette.colors.border,
    borderWidth: 1,
    borderRadius: palette.borderRadius.sm,
    paddingHorizontal: 8,
    paddingVertical: 10,
    marginRight: 4,
  },
  qtyAdjText: {
    color: palette.colors.textBright,
    fontSize: 10,
    fontWeight: '700',
    fontFamily: palette.fonts.mono,
  },
  textInput: {
    flex: 1,
    backgroundColor: palette.colors.bgHeader,
    borderColor: palette.colors.border,
    borderWidth: 1,
    borderRadius: palette.borderRadius.sm,
    color: palette.colors.textBright,
    fontFamily: palette.fonts.mono,
    fontSize: 14,
    paddingHorizontal: palette.spacing.md,
    paddingVertical: 8,
    marginRight: 4,
    textAlign: 'center',
  },
  submitBtn: {
    height: 48,
    borderRadius: palette.borderRadius.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: palette.spacing.md,
  },
  submitBtnText: {
    color: palette.colors.onAccent,
    fontSize: 14,
    fontWeight: '800',
    letterSpacing: 1,
  },
});
