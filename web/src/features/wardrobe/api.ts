import { request, upload, e, show } from "../../http";
import type {
  CreateItemBody,
  CreateStockBody,
  ItemView,
  KeeperView,
  MeasurementSheet,
  MyItems,
  PullBody,
  PutKeeperBody,
  SaveSheetBody,
  SheetRow,
  Stock,
  StockItemView,
  Tracker,
  UpdateItemBody,
  UpdateStockBody,
} from "../../types";

export const wardrobeApi = {
  tracker: (showId: string) => request<Tracker>("GET", `${show(showId)}/wardrobe`),
  createItem: (showId: string, body: CreateItemBody) => request<ItemView>("POST", `${show(showId)}/wardrobe/items`, body),
  updateItem: (showId: string, itemId: string, body: UpdateItemBody) =>
    request<ItemView>("PATCH", `${show(showId)}/wardrobe/items/${e(itemId)}`, body),
  deleteItem: (showId: string, itemId: string) => request<void>("DELETE", `${show(showId)}/wardrobe/items/${e(itemId)}`),
  pullFromStock: (showId: string, body: PullBody) => request<ItemView>("POST", `${show(showId)}/wardrobe/pull`, body),
  myItems: (showId: string) => request<MyItems>("GET", `${show(showId)}/wardrobe/mine`),
  uploadShowPhoto: (showId: string, blob: Blob) => upload(`${show(showId)}/photos`, blob),
  measurementSheets: (showId: string) => request<SheetRow[]>("GET", `${show(showId)}/measurements`),
  measurements: (showId: string, userId: string) => request<MeasurementSheet>("GET", `${show(showId)}/measurements/${e(userId)}`),
  saveMeasurements: (showId: string, userId: string, body: SaveSheetBody) =>
    request<MeasurementSheet>("PATCH", `${show(showId)}/measurements/${e(userId)}`, body),
  stock: (theaterId: string) => request<Stock>("GET", `/theaters/${e(theaterId)}/stock`),
  createStock: (theaterId: string, body: CreateStockBody) => request<StockItemView>("POST", `/theaters/${e(theaterId)}/stock`, body),
  updateStock: (theaterId: string, itemId: string, body: UpdateStockBody) =>
    request<StockItemView>("PATCH", `/theaters/${e(theaterId)}/stock/${e(itemId)}`, body),
  deleteStock: (theaterId: string, itemId: string) => request<void>("DELETE", `/theaters/${e(theaterId)}/stock/${e(itemId)}`),
  uploadStockPhoto: (theaterId: string, blob: Blob) => upload(`/theaters/${e(theaterId)}/photos`, blob),
  keepers: (theaterId: string) => request<KeeperView[]>("GET", `/theaters/${e(theaterId)}/keepers`),
  putKeeper: (theaterId: string, body: PutKeeperBody) => request<KeeperView[]>("PUT", `/theaters/${e(theaterId)}/keepers`, body),
  removeKeeper: (theaterId: string, userId: string) => request<KeeperView[]>("DELETE", `/theaters/${e(theaterId)}/keepers/${e(userId)}`),
};
